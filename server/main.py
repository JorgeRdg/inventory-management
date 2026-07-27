import itertools
import math
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from pydantic import BaseModel, Field
from mock_data import inventory_items, orders, demand_forecasts, backlog_items, spending_summary, monthly_spending, category_spending, recent_transactions, purchase_orders, suppliers, SUPPLIER_LEAD_TIMES, restock_orders

app = FastAPI(title="Factory Inventory Management System")

# Quarter mapping for date filtering
QUARTER_MAP = {
    'Q1-2025': ['2025-01', '2025-02', '2025-03'],
    'Q2-2025': ['2025-04', '2025-05', '2025-06'],
    'Q3-2025': ['2025-07', '2025-08', '2025-09'],
    'Q4-2025': ['2025-10', '2025-11', '2025-12']
}

def filter_by_month(items: list, month: Optional[str]) -> list:
    """Filter items by month/quarter based on order_date field"""
    if not month or month == 'all':
        return items

    if month.startswith('Q'):
        # Handle quarters
        if month in QUARTER_MAP:
            months = QUARTER_MAP[month]
            return [item for item in items if any(m in item.get('order_date', '') for m in months)]
    else:
        # Direct month match
        return [item for item in items if month in item.get('order_date', '')]

    return items

def apply_filters(items: list, warehouse: Optional[str] = None, category: Optional[str] = None,
                 status: Optional[str] = None) -> list:
    """Apply common filters to a list of items"""
    filtered = items

    if warehouse and warehouse != 'all':
        filtered = [item for item in filtered if item.get('warehouse') == warehouse]

    if category and category != 'all':
        filtered = [item for item in filtered if item.get('category', '').lower() == category.lower()]

    if status and status != 'all':
        filtered = [item for item in filtered if item.get('status', '').lower() == status.lower()]

    return filtered

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Data models
class InventoryItem(BaseModel):
    id: str
    sku: str
    name: str
    category: str
    warehouse: str
    quantity_on_hand: int
    reorder_point: int
    unit_cost: float
    location: str
    last_updated: str

class Order(BaseModel):
    id: str
    order_number: str
    customer: str
    items: List[dict]
    status: str
    order_date: str
    expected_delivery: str
    total_value: float
    actual_delivery: Optional[str] = None
    warehouse: Optional[str] = None
    category: Optional[str] = None

class DemandForecast(BaseModel):
    id: str
    item_sku: str
    item_name: str
    current_demand: int
    forecasted_demand: int
    trend: str
    period: str
    # response_model strips fields absent from the model, so unit_cost and
    # supplier must be declared here or GET /api/demand silently drops them.
    unit_cost: float
    supplier: str

class BacklogItem(BaseModel):
    id: str
    order_id: str
    item_sku: str
    item_name: str
    quantity_needed: int
    quantity_available: int
    days_delayed: int
    priority: str
    has_purchase_order: Optional[bool] = False

class PurchaseOrder(BaseModel):
    id: str
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    status: str
    created_date: str
    notes: Optional[str] = None

class CreatePurchaseOrderRequest(BaseModel):
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    notes: Optional[str] = None

class Supplier(BaseModel):
    name: str
    lead_time_days: int

class RestockLine(BaseModel):
    item_sku: str
    item_name: str
    supplier: str
    lead_time_days: int
    unit_cost: float
    current_demand: int
    forecasted_demand: int
    shortfall_gap: int
    recommended_quantity: int
    line_cost: float
    funding_status: str  # "full" | "partial" | "unfunded"
    coverage_percent: float

class ExcludedItem(BaseModel):
    item_sku: str
    item_name: str
    trend: str
    shortfall_gap: int
    reason: str

class RestockShipment(BaseModel):
    supplier: str
    lead_time_days: int
    expected_delivery: str
    shipment_cost: float
    line_count: int
    unit_count: int
    lines: List[RestockLine]

class BudgetHint(BaseModel):
    min: int
    max: int
    step: int
    default: int

class RestockRecommendationResponse(BaseModel):
    budget: float
    budget_hint: BudgetHint
    total_shortfall_cost: float
    total_shortfall_units: int
    allocated_cost: float
    unallocated_budget: float
    funded_units: int
    funded_line_count: int
    candidate_count: int
    coverage_percent_units: float
    coverage_percent_cost: float
    recommendations: List[RestockLine]
    excluded: List[ExcludedItem]
    shipments: List[RestockShipment]

class RestockOrder(BaseModel):
    id: str
    order_number: str
    status: str
    budget: float
    total_cost: float
    unallocated_budget: float
    submitted_at: str
    earliest_delivery: Optional[str] = None
    latest_delivery: Optional[str] = None
    shipment_count: int
    line_count: int
    total_units: int
    shipments: List[RestockShipment]
    notes: Optional[str] = None

class CreateRestockOrderRequest(BaseModel):
    budget: float = Field(ge=0)
    notes: Optional[str] = None

# --- Restocking helpers -----------------------------------------------------

_restock_seq = itertools.count(1)  # monotone even if tests restore restock_orders

def _now() -> datetime:
    """Single clock seam so tests can pin time if they ever need to."""
    return datetime.now()

def _fmt(dt: datetime) -> str:
    # Matches the "%Y-%m-%dT%H:%M:%S" shape used in orders.json, so the
    # existing Orders.vue formatDate() works on restock dates unchanged.
    return dt.strftime("%Y-%m-%dT%H:%M:%S")

# Display order: largest shortfall gap first (what the table shows).
# Allocation order: cheapest unit cost first -- greedy on shortfall-units-per-
# dollar, which is optimal for "units covered" and, unlike skipping unaffordable
# high-gap items, is monotone in budget (more budget never funds fewer units).
DISPLAY_KEY = lambda c: (-c["shortfall_gap"], c["unit_cost"], c["item_sku"])
ALLOCATE_KEY = lambda c: (c["unit_cost"], -c["shortfall_gap"], c["item_sku"])

def build_restock_plan(budget: float, now: datetime) -> dict:
    """Budget-constrained restock plan derived from the demand forecast.

    All money math is done in integer cents to avoid float drift
    (24.99 * 120 == 2998.7999999999997 in plain floats).
    """
    candidates = []
    excluded = []

    for f in demand_forecasts:
        gap = f["forecasted_demand"] - f["current_demand"]
        if gap <= 0:
            excluded.append({
                "item_sku": f["item_sku"],
                "item_name": f["item_name"],
                "trend": f["trend"],
                "shortfall_gap": gap,
                "reason": "non_positive_shortfall"
            })
            continue
        candidates.append({
            "item_sku": f["item_sku"],
            "item_name": f["item_name"],
            "supplier": f["supplier"],
            "lead_time_days": SUPPLIER_LEAD_TIMES[f["supplier"]],
            "unit_cost": f["unit_cost"],
            "current_demand": f["current_demand"],
            "forecasted_demand": f["forecasted_demand"],
            "shortfall_gap": gap
        })

    total_shortfall_cost = round(sum(c["shortfall_gap"] * c["unit_cost"] for c in candidates), 2)
    total_shortfall_units = sum(c["shortfall_gap"] for c in candidates)

    remaining_cents = round(budget * 100)
    for c in sorted(candidates, key=ALLOCATE_KEY):
        unit_cents = round(c["unit_cost"] * 100)
        qty = min(c["shortfall_gap"], remaining_cents // unit_cents) if unit_cents > 0 else 0
        # Deliberately continue (never break) when qty < gap -- that is what
        # keeps allocation monotone in budget.
        remaining_cents -= qty * unit_cents
        c["recommended_quantity"] = qty
        c["line_cost"] = round(qty * unit_cents / 100, 2)
        c["funding_status"] = "full" if qty == c["shortfall_gap"] else ("partial" if qty > 0 else "unfunded")
        c["coverage_percent"] = round(qty / c["shortfall_gap"] * 100, 1)

    allocated_cost = round(round(budget * 100) - remaining_cents, 0) / 100
    unallocated_budget = round(remaining_cents / 100, 2)
    funded_units = sum(c["recommended_quantity"] for c in candidates)
    funded_line_count = sum(1 for c in candidates if c["recommended_quantity"] > 0)

    # Group funded lines into one shipment per supplier, earliest arrival first.
    by_supplier = {}
    for c in candidates:
        if c["recommended_quantity"] <= 0:
            continue
        by_supplier.setdefault(c["supplier"], []).append(c)

    shipments = []
    for supplier_name, lines in by_supplier.items():
        lead_time_days = SUPPLIER_LEAD_TIMES[supplier_name]
        sorted_lines = sorted(lines, key=DISPLAY_KEY)
        shipments.append({
            "supplier": supplier_name,
            "lead_time_days": lead_time_days,
            "expected_delivery": _fmt(now + timedelta(days=lead_time_days)),
            "shipment_cost": round(sum(l["line_cost"] for l in sorted_lines), 2),
            "line_count": len(sorted_lines),
            "unit_count": sum(l["recommended_quantity"] for l in sorted_lines),
            "lines": sorted_lines
        })
    shipments.sort(key=lambda s: (s["lead_time_days"], s["supplier"]))

    return {
        "budget": budget,
        "total_shortfall_cost": total_shortfall_cost,
        "total_shortfall_units": total_shortfall_units,
        "allocated_cost": allocated_cost,
        "unallocated_budget": unallocated_budget,
        "funded_units": funded_units,
        "funded_line_count": funded_line_count,
        "candidate_count": len(candidates),
        "coverage_percent_units": round(funded_units / total_shortfall_units * 100, 1) if total_shortfall_units else 0.0,
        "coverage_percent_cost": round(allocated_cost / total_shortfall_cost * 100, 1) if total_shortfall_cost else 0.0,
        "recommendations": sorted(candidates, key=DISPLAY_KEY),
        "excluded": excluded,
        "shipments": shipments
    }

def get_budget_hint() -> dict:
    """Derive slider bounds from the data instead of hardcoding them, so a
    fixed range doesn't waste travel on budgets past full coverage."""
    plan = build_restock_plan(budget=10 ** 12, now=_now())
    total = plan["total_shortfall_cost"]
    max_budget = int(math.ceil(total / 1000) * 1000 + 1000)
    default_budget = int(round(total * 0.5 / 100) * 100)
    return {"min": 0, "max": max_budget, "step": 100, "default": default_budget}

# API endpoints
@app.get("/")
def root():
    return {"message": "Factory Inventory Management System API", "version": "1.0.0"}

@app.get("/api/inventory", response_model=List[InventoryItem])
def get_inventory(
    warehouse: Optional[str] = None,
    category: Optional[str] = None
):
    """Get all inventory items with optional filtering"""
    return apply_filters(inventory_items, warehouse, category)

@app.get("/api/inventory/{item_id}", response_model=InventoryItem)
def get_inventory_item(item_id: str):
    """Get a specific inventory item"""
    item = next((item for item in inventory_items if item["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@app.get("/api/orders", response_model=List[Order])
def get_orders(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get all orders with optional filtering"""
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)
    return filtered_orders

@app.get("/api/orders/{order_id}", response_model=Order)
def get_order(order_id: str):
    """Get a specific order"""
    order = next((order for order in orders if order["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/api/demand", response_model=List[DemandForecast])
def get_demand_forecasts():
    """Get demand forecasts"""
    return demand_forecasts

@app.get("/api/backlog", response_model=List[BacklogItem])
def get_backlog():
    """Get backlog items with purchase order status"""
    # Add has_purchase_order flag to each backlog item
    result = []
    for item in backlog_items:
        item_dict = dict(item)
        # Check if this backlog item has a purchase order
        has_po = any(po["backlog_item_id"] == item["id"] for po in purchase_orders)
        item_dict["has_purchase_order"] = has_po
        result.append(item_dict)
    return result

@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get summary statistics for dashboard with optional filtering"""
    # Filter inventory
    filtered_inventory = apply_filters(inventory_items, warehouse, category)

    # Filter orders
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)

    total_inventory_value = sum(item["quantity_on_hand"] * item["unit_cost"] for item in filtered_inventory)
    low_stock_items = len([item for item in filtered_inventory if item["quantity_on_hand"] <= item["reorder_point"]])
    pending_orders = len([order for order in filtered_orders if order["status"] in ["Processing", "Backordered"]])
    total_backlog_items = len(backlog_items)

    return {
        "total_inventory_value": round(total_inventory_value, 2),
        "low_stock_items": low_stock_items,
        "pending_orders": pending_orders,
        "total_backlog_items": total_backlog_items,
        "total_orders_value": sum(order["total_value"] for order in filtered_orders)
    }

@app.get("/api/spending/summary")
def get_spending_summary():
    """Get spending summary statistics"""
    return spending_summary

@app.get("/api/spending/monthly")
def get_monthly_spending():
    """Get monthly spending breakdown"""
    return monthly_spending

@app.get("/api/spending/categories")
def get_category_spending():
    """Get spending by category"""
    return category_spending

@app.get("/api/spending/transactions")
def get_recent_transactions():
    """Get recent transactions"""
    return recent_transactions

@app.get("/api/reports/quarterly")
def get_quarterly_reports():
    """Get quarterly performance reports"""
    # Calculate quarterly statistics from orders
    quarters = {}

    for order in orders:
        order_date = order.get('order_date', '')
        # Determine quarter
        if '2025-01' in order_date or '2025-02' in order_date or '2025-03' in order_date:
            quarter = 'Q1-2025'
        elif '2025-04' in order_date or '2025-05' in order_date or '2025-06' in order_date:
            quarter = 'Q2-2025'
        elif '2025-07' in order_date or '2025-08' in order_date or '2025-09' in order_date:
            quarter = 'Q3-2025'
        elif '2025-10' in order_date or '2025-11' in order_date or '2025-12' in order_date:
            quarter = 'Q4-2025'
        else:
            continue

        if quarter not in quarters:
            quarters[quarter] = {
                'quarter': quarter,
                'total_orders': 0,
                'total_revenue': 0,
                'delivered_orders': 0,
                'avg_order_value': 0
            }

        quarters[quarter]['total_orders'] += 1
        quarters[quarter]['total_revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            quarters[quarter]['delivered_orders'] += 1

    # Calculate averages and fulfillment rate
    result = []
    for q, data in quarters.items():
        if data['total_orders'] > 0:
            data['avg_order_value'] = round(data['total_revenue'] / data['total_orders'], 2)
            data['fulfillment_rate'] = round((data['delivered_orders'] / data['total_orders']) * 100, 1)
        result.append(data)

    # Sort by quarter
    result.sort(key=lambda x: x['quarter'])
    return result

@app.get("/api/reports/monthly-trends")
def get_monthly_trends():
    """Get month-over-month trends"""
    months = {}

    for order in orders:
        order_date = order.get('order_date', '')
        if not order_date:
            continue

        # Extract month (format: YYYY-MM-DD)
        month = order_date[:7]  # Gets YYYY-MM

        if month not in months:
            months[month] = {
                'month': month,
                'order_count': 0,
                'revenue': 0,
                'delivered_count': 0
            }

        months[month]['order_count'] += 1
        months[month]['revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            months[month]['delivered_count'] += 1

    # Convert to list and sort
    result = list(months.values())
    result.sort(key=lambda x: x['month'])
    return result

@app.get("/api/suppliers", response_model=List[Supplier])
def get_suppliers():
    """Get all restocking suppliers with their delivery lead times"""
    return suppliers

@app.get("/api/restock/recommendations", response_model=RestockRecommendationResponse)
def get_restock_recommendations(budget: Optional[float] = Query(None, ge=0)):
    """Get a budget-constrained restocking plan derived from the demand forecast.

    If budget is omitted, plans against the full shortfall so the client can
    read budget_hint before the user has picked a value.
    """
    budget_hint = get_budget_hint()
    effective_budget = budget if budget is not None else budget_hint["default"]
    plan = build_restock_plan(effective_budget, _now())
    plan["budget_hint"] = budget_hint
    return plan

@app.post("/api/restock/orders", response_model=RestockOrder, status_code=201)
def create_restock_order(request: CreateRestockOrderRequest):
    """Submit a restocking order for the given budget.

    The plan is re-derived server-side from the budget alone -- client line
    items are never trusted, so client and server can never disagree.
    """
    now = _now()
    plan = build_restock_plan(request.budget, now)

    if plan["funded_line_count"] == 0:
        raise HTTPException(status_code=400, detail="Budget is too small to fund any restocking line")

    seq = next(_restock_seq)
    order = {
        "id": str(seq),
        "order_number": f"RST-{now.year}-{seq:04d}",
        "status": "Submitted",
        "budget": request.budget,
        "total_cost": plan["allocated_cost"],
        "unallocated_budget": plan["unallocated_budget"],
        "submitted_at": _fmt(now),
        "earliest_delivery": min((s["expected_delivery"] for s in plan["shipments"]), default=None),
        "latest_delivery": max((s["expected_delivery"] for s in plan["shipments"]), default=None),
        "shipment_count": len(plan["shipments"]),
        "line_count": plan["funded_line_count"],
        "total_units": plan["funded_units"],
        "shipments": plan["shipments"],
        "notes": request.notes
    }
    restock_orders.append(order)
    return order

@app.get("/api/restock/orders", response_model=List[RestockOrder])
def get_restock_orders():
    """Get all submitted restock orders, newest first"""
    return list(reversed(restock_orders))

@app.get("/api/restock/orders/{order_id}", response_model=RestockOrder)
def get_restock_order(order_id: str):
    """Get a specific restock order"""
    order = next((o for o in restock_orders if o["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail=f"Restock order {order_id} not found")
    return order

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
