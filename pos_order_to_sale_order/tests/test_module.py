# Copyright (C) 2022-Today GRAP (http://www.grap.coop)
# @author Sylvain LE GAL (https://twitter.com/legalsylvain)
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged("post_install", "-at_install")
class TestUi(TestPointOfSaleHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.whiteboard_pen.is_storable = True
        cls.wall_shelf.is_storable = True
        cls.pos_partner = cls.env["res.partner"].create(
            {
                "name": "Pos Partner",
                "is_company": False,
                "email": "let@it.be",
            }
        )
        cls.customer_account_payment_method = cls.env["pos.payment.method"].create(
            {
                "name": "Customer Account",
                "type": "pay_later",
            }
        )

    def _prepare_pos_for_tour(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()

        # Make the test compatible with pos_minimize_menu
        if "iface_important_buttons" in self.main_pos_config._fields:
            self.main_pos_config.iface_important_buttons = (
                "CreateOrderButton,OrderlineCustomerNoteButton"
            )

    def _assert_invoiced_sale_order(self, order):
        self.assertAlmostEqual(
            order.amount_total,
            5.18,
            places=2,
            msg="Total Amount must be equal to 5.18",
        )
        self.assertEqual(order.state, "sale", "Order state must be equal to 'sale'")
        self.assertEqual(
            order.delivery_status, "full", "Delivery status must be equal to 'full'"
        )
        self.assertEqual(
            order.invoice_status,
            "invoiced",
            "Invoice status must be equal to 'invoiced'",
        )
        self.assertNotIn(
            "Product Note",
            order.order_line[0].name,
            "'Product Note' must not be in the first sale order line description",
        )
        self.assertIn(
            "Product Note",
            order.order_line[1].name,
            "'Product Note' must be in the second sale order line description",
        )

    def test_pos_order_to_sale_order(self):
        self._prepare_pos_for_tour()

        before_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )

        self.start_tour(
            f"/pos/ui/{self.main_pos_config.id}",
            "PosOrderToSaleOrderTour",
            login="pos_user",
        )

        after_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )

        self.assertEqual(len(before_orders) + 1, len(after_orders))
        self._assert_invoiced_sale_order(after_orders[-1])

    def test_pos_order_to_sale_order_one_shot(self):
        self.main_pos_config.iface_create_sale_order_default = "invoiced"
        self._prepare_pos_for_tour()

        before_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )

        self.start_tour(
            f"/pos/ui/{self.main_pos_config.id}",
            "PosOrderToSaleOrderOneShotTour",
            login="pos_user",
        )

        after_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )

        self.assertEqual(len(before_orders) + 1, len(after_orders))
        self._assert_invoiced_sale_order(after_orders[-1])

    def test_pos_order_to_sale_order_validate(self):
        self.main_pos_config.write(
            {
                "iface_create_sale_order_default": "invoiced",
                "iface_create_sale_order_on_validate": True,
                "payment_method_ids": [
                    (4, self.customer_account_payment_method.id),
                ],
            }
        )
        self._prepare_pos_for_tour()

        before_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )
        before_pos_orders = self.env["pos.order"].search_count([])

        self.start_tour(
            f"/pos/ui/{self.main_pos_config.id}",
            "PosOrderToSaleOrderValidateTour",
            login="pos_user",
        )

        after_orders = self.env["sale.order"].search(
            [("partner_id", "=", self.pos_partner.id)],
            order="id",
        )
        after_pos_orders = self.env["pos.order"].search_count([])

        self.assertEqual(len(before_orders) + 1, len(after_orders))
        self.assertEqual(
            before_pos_orders,
            after_pos_orders,
            "Paying with Customer Account must not create a PoS order",
        )
        self._assert_invoiced_sale_order(after_orders[-1])

    def test_pos_conversion_checks_product_and_uses_cashier(self):
        self._prepare_pos_for_tour()
        session = self.main_pos_config.current_session_id
        product = self.whiteboard_pen.product_variant_id
        payload = {
            "session_id": session.id,
            "partner_id": self.pos_partner.id,
            "user_id": self.pos_admin.id,
            "lines": [
                {
                    "product_id": product.id,
                    "qty": 1,
                    "price_unit": 1,
                }
            ],
        }
        orders = self.env["sale.order"].with_user(self.pos_user)
        result = orders.create_order_from_pos(payload, "draft")
        order = self.env["sale.order"].browse(result["sale_order_id"])
        self.assertEqual(order.user_id, self.pos_user)
        self.assertEqual(order.order_line.discount, 0)

        unavailable = self.env["product.product"].create({"name": "Not sold in POS"})
        payload["lines"][0]["product_id"] = unavailable.id
        with self.assertRaises(AccessError):
            orders.create_order_from_pos(payload, "draft")

    def test_shop_sale_session_totals(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        self.assertEqual(session.shop_sale_order_count, 0)
        self.assertEqual(session.shop_sale_amount_total, 0.0)

        # PoS users lack Sales ACLs; production create_order_from_pos uses sudo.
        sale_order = (
            self.env["sale.order"]
            .sudo()
            .create(
                {
                    "partner_id": self.pos_partner.id,
                    "pos_session_id": session.id,
                    "order_line": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.whiteboard_pen.product_variant_id.id,
                                "product_uom_qty": 2,
                            },
                        )
                    ],
                }
            )
        )
        session.invalidate_recordset(
            ["shop_sale_order_count", "shop_sale_amount_total"]
        )
        self.assertEqual(session.shop_sale_order_count, 1)
        self.assertAlmostEqual(
            session.shop_sale_amount_total, sale_order.amount_total, places=2
        )
        cashier_session = session.with_user(self.pos_user)
        self.assertEqual(cashier_session.shop_sale_order_count, 1)
        self.assertAlmostEqual(
            cashier_session.shop_sale_amount_total, sale_order.amount_total, places=2
        )

        other_company = self.env["res.company"].create({"name": "Other shop company"})
        self.pos_user.company_ids |= other_company
        report = self.env["pos.shop.sale.report"].with_user(self.pos_user)
        domain = [("sale_order_id", "=", sale_order.id)]
        cashier_row = report.with_context(
            allowed_company_ids=[session.company_id.id]
        ).search(domain)
        self.assertTrue(cashier_row)
        self.assertEqual(
            cashier_row.action_open_document()["tag"], "display_notification"
        )
        self.assertFalse(
            report.with_context(allowed_company_ids=[other_company.id]).search(domain)
        )

        sale_order.action_cancel()
        session.invalidate_recordset(
            ["shop_sale_order_count", "shop_sale_amount_total"]
        )
        self.assertEqual(session.shop_sale_order_count, 0)
        self.assertEqual(session.shop_sale_amount_total, 0.0)
