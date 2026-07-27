"""
Tests for restocking API endpoints (suppliers, recommendations, orders).
"""
import pytest


class TestSupplierEndpoints:
    """Test suite for supplier endpoints."""

    def test_get_suppliers(self, client):
        """Test getting all suppliers."""
        response = client.get("/api/suppliers")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

    def test_supplier_lead_time_range(self, client):
        """Test that every supplier has a lead time between 7 and 14 days."""
        response = client.get("/api/suppliers")
        data = response.json()

        for supplier in data:
            assert "name" in supplier
            assert "lead_time_days" in supplier
            assert 7 <= supplier["lead_time_days"] <= 14

    def test_every_forecast_supplier_has_a_supplier_record(self, client):
        """Test that every demand forecast's supplier exists in /api/suppliers."""
        suppliers_response = client.get("/api/suppliers")
        supplier_names = {s["name"] for s in suppliers_response.json()}

        demand_response = client.get("/api/demand")
        for forecast in demand_response.json():
            assert forecast["supplier"] in supplier_names, \
                f"Supplier {forecast['supplier']} for {forecast['item_sku']} not found in /api/suppliers"


class TestDemandForecastCostFields:
    """Test suite guarding the DemandForecast model update for restocking."""

    def test_demand_forecasts_have_unit_cost_and_supplier(self, client):
        """Test that every demand forecast has unit_cost and supplier fields."""
        response = client.get("/api/demand")
        data = response.json()

        assert len(data) > 0
        for forecast in data:
            assert "unit_cost" in forecast
            assert "supplier" in forecast
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["supplier"], str)
            assert forecast["supplier"] != ""


class TestRestockRecommendationsEndpoint:
    """Test suite for the budget-constrained restocking recommendations endpoint."""

    def test_get_recommendations_default(self, client):
        """Test getting recommendations without an explicit budget."""
        response = client.get("/api/restock/recommendations")
        assert response.status_code == 200

        data = response.json()
        for field in ["budget", "budget_hint", "total_shortfall_cost", "total_shortfall_units",
                      "allocated_cost", "unallocated_budget", "funded_units", "funded_line_count",
                      "candidate_count", "coverage_percent_units", "coverage_percent_cost",
                      "recommendations", "excluded", "shipments"]:
            assert field in data, f"Missing {field} in recommendations response"

    def test_recommendations_exclude_negative_shortfall(self, client):
        """Test that MTR-304 (decreasing trend) is excluded, not recommended."""
        response = client.get("/api/restock/recommendations?budget=3400")
        data = response.json()

        recommended_skus = [r["item_sku"] for r in data["recommendations"]]
        excluded_skus = [e["item_sku"] for e in data["excluded"]]

        assert "MTR-304" not in recommended_skus
        assert "MTR-304" in excluded_skus

    def test_recommendations_total_shortfall(self, client):
        """Test the total shortfall cost and units across all candidates."""
        response = client.get("/api/restock/recommendations?budget=0")
        data = response.json()

        assert abs(data["total_shortfall_cost"] - 6860.48) < 0.01
        assert data["total_shortfall_units"] == 408

    @pytest.mark.parametrize("budget", [0, 500, 1000, 3400, 6860, 10000])
    def test_recommendations_never_exceed_budget(self, client, budget):
        """Test that allocated cost never exceeds the requested budget."""
        response = client.get(f"/api/restock/recommendations?budget={budget}")
        data = response.json()

        assert data["allocated_cost"] <= budget + 0.01

    def test_recommendations_line_cost_calculation(self, client):
        """Test that each line's cost equals quantity times unit cost."""
        response = client.get("/api/restock/recommendations?budget=3400")
        data = response.json()

        for line in data["recommendations"]:
            expected = line["recommended_quantity"] * line["unit_cost"]
            assert abs(line["line_cost"] - expected) < 0.01

    def test_recommendations_allocated_equals_sum_of_lines(self, client):
        """Test that allocated_cost equals the sum of all recommended line costs."""
        response = client.get("/api/restock/recommendations?budget=3400")
        data = response.json()

        total = sum(line["line_cost"] for line in data["recommendations"])
        assert abs(data["allocated_cost"] - total) < 0.01

    def test_recommendations_quantity_never_exceeds_shortfall(self, client):
        """Test that recommended quantity never exceeds the shortfall gap."""
        response = client.get("/api/restock/recommendations?budget=10000")
        data = response.json()

        for line in data["recommendations"]:
            assert line["recommended_quantity"] <= line["shortfall_gap"]

    def test_recommendations_display_order(self, client):
        """Test that recommendations are displayed by shortfall gap descending."""
        response = client.get("/api/restock/recommendations?budget=3400")
        data = response.json()

        gaps = [line["shortfall_gap"] for line in data["recommendations"]]
        assert gaps == sorted(gaps, reverse=True)

    def test_recommendations_all_candidates_returned(self, client):
        """Test that all 8 positive-shortfall candidates are always returned as rows."""
        for budget in [0, 3400, 10000]:
            response = client.get(f"/api/restock/recommendations?budget={budget}")
            data = response.json()
            assert len(data["recommendations"]) == 8

    def test_recommendations_monotone_in_budget(self, client):
        """Test that funded units and allocated cost never decrease as budget increases.

        This is the test that encodes the allocation-order decision: a skip-based
        allocation (fully fund the top-ranked affordable item, skip the rest) is
        NOT monotone -- a larger budget can fund fewer units. Allocating
        cheapest-unit-cost-first is monotone. This test fails under the former
        and passes under the latter.
        """
        prev_units = -1
        prev_cost = -1.0
        for budget in range(0, 10001, 500):
            response = client.get(f"/api/restock/recommendations?budget={budget}")
            data = response.json()
            assert data["funded_units"] >= prev_units, \
                f"funded_units decreased at budget={budget}"
            assert data["allocated_cost"] >= prev_cost - 0.01, \
                f"allocated_cost decreased at budget={budget}"
            prev_units = data["funded_units"]
            prev_cost = data["allocated_cost"]

    def test_recommendations_full_coverage_leaves_unallocated(self, client):
        """Test that a budget covering the full shortfall leaves the expected remainder."""
        response = client.get("/api/restock/recommendations?budget=10000")
        data = response.json()

        assert data["coverage_percent_units"] == 100.0
        assert abs(data["unallocated_budget"] - 3139.52) < 0.01

    def test_recommendations_zero_budget(self, client):
        """Test that a zero budget returns 200 with every line unfunded."""
        response = client.get("/api/restock/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert len(data["recommendations"]) == 8
        for line in data["recommendations"]:
            assert line["recommended_quantity"] == 0
            assert line["funding_status"] == "unfunded"

    def test_recommendations_negative_budget_returns_422(self, client):
        """Test that a negative budget is rejected as a validation error."""
        response = client.get("/api/restock/recommendations?budget=-100")
        assert response.status_code == 422

    def test_recommendations_shipments_partition_funded_lines(self, client):
        """Test that shipments exactly partition the funded recommendation lines."""
        response = client.get("/api/restock/recommendations?budget=3400")
        data = response.json()

        funded_skus = {line["item_sku"] for line in data["recommendations"]
                       if line["recommended_quantity"] > 0}
        shipment_skus = set()
        for shipment in data["shipments"]:
            for line in shipment["lines"]:
                shipment_skus.add(line["item_sku"])
            expected_cost = sum(l["line_cost"] for l in shipment["lines"])
            assert abs(shipment["shipment_cost"] - expected_cost) < 0.01

        assert shipment_skus == funded_skus

    def test_recommendations_shipments_sorted_by_lead_time(self, client):
        """Test that shipments are sorted by lead time, earliest first."""
        response = client.get("/api/restock/recommendations?budget=10000")
        data = response.json()

        lead_times = [s["lead_time_days"] for s in data["shipments"]]
        assert lead_times == sorted(lead_times)


class TestRestockOrderSubmission:
    """Test suite for submitting and retrieving restock orders."""

    def test_place_restock_order(self, client):
        """Test placing a restock order and finding it in the order list."""
        response = client.post("/api/restock/orders", json={"budget": 3400})
        assert response.status_code == 201

        order = response.json()
        assert "id" in order
        assert "order_number" in order
        assert "shipments" in order

        list_response = client.get("/api/restock/orders")
        order_ids = [o["id"] for o in list_response.json()]
        assert order["id"] in order_ids

    def test_place_restock_order_matches_recommendation(self, client):
        """Test that the submitted order's total cost matches the recommendation preview."""
        rec_response = client.get("/api/restock/recommendations?budget=3400")
        rec_data = rec_response.json()

        order_response = client.post("/api/restock/orders", json={"budget": 3400})
        order_data = order_response.json()

        assert abs(order_data["total_cost"] - rec_data["allocated_cost"]) < 0.01

    def test_place_restock_order_delivery_dates_match_lead_times(self, client):
        """Test that each shipment's delivery date is submitted_at plus its lead time."""
        from datetime import datetime

        response = client.post("/api/restock/orders", json={"budget": 6860})
        order = response.json()

        submitted_at = datetime.strptime(order["submitted_at"], "%Y-%m-%dT%H:%M:%S")
        for shipment in order["shipments"]:
            expected_delivery = datetime.strptime(shipment["expected_delivery"], "%Y-%m-%dT%H:%M:%S")
            assert (expected_delivery - submitted_at).days == shipment["lead_time_days"]

    def test_place_restock_order_insufficient_budget_returns_400(self, client):
        """Test that a budget too small to fund any line returns 400."""
        response = client.post("/api/restock/orders", json={"budget": 1})
        assert response.status_code == 400

    def test_place_restock_order_negative_budget_returns_422(self, client):
        """Test that a negative budget on submission returns a validation error."""
        response = client.post("/api/restock/orders", json={"budget": -50})
        assert response.status_code == 422

    def test_get_restock_order_by_id(self, client):
        """Test retrieving a specific restock order by id."""
        create_response = client.post("/api/restock/orders", json={"budget": 3400})
        created = create_response.json()

        get_response = client.get(f"/api/restock/orders/{created['id']}")
        assert get_response.status_code == 200
        assert get_response.json()["id"] == created["id"]

    def test_get_nonexistent_restock_order_returns_404(self, client):
        """Test that requesting an unknown restock order id returns 404."""
        response = client.get("/api/restock/orders/nonexistent-id")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_place_restock_order_does_not_affect_customer_orders(self, client):
        """Test that submitting a restock order leaves customer orders and revenue untouched."""
        orders_before = client.get("/api/orders").json()
        summary_before = client.get("/api/dashboard/summary").json()

        client.post("/api/restock/orders", json={"budget": 3400})

        orders_after = client.get("/api/orders").json()
        summary_after = client.get("/api/dashboard/summary").json()

        assert len(orders_after) == len(orders_before)
        assert abs(summary_after["total_orders_value"] - summary_before["total_orders_value"]) < 0.01
