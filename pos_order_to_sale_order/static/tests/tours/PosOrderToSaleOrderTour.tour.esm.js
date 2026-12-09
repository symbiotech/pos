/** @odoo-module **/
/* global posmodel */
/*
    Copyright (C) 2022-Today GRAP (http://www.grap.coop)
    @author Sylvain LE GAL (https://twitter.com/legalsylvain)
    License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html
*/

import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as FeedbackScreen from "@point_of_sale/../tests/pos/tours/utils/feedback_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as PosOrderToSaleOrderScreen from "./helpers/PosOrderToSaleOrderMethods.esm";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import {ConnectionLostError} from "@web/core/network/rpc";
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("PosOrderToSaleOrderTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Whiteboard Pen", "1"),
            ProductScreen.addOrderline("Wall Shelf Unit", "1"),
            ProductScreen.addCustomerNote("Product Note"),
            ProductScreen.clickPartnerButton(),
            ProductScreen.clickCustomer("Pos Partner"),
            PosOrderToSaleOrderScreen.clickCreateOrderButton(),
            PosOrderToSaleOrderScreen.clickCreateInvoicedOrderButton(),
            ProductScreen.closePos(),
        ].flat(),
});

registry.category("web_tour.tours").add("PosOrderToSaleOrderOneShotTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Whiteboard Pen", "1"),
            {
                content: "Save the first line as part of a synced draft",
                trigger: ".product-screen",
                async run() {
                    const order = posmodel.getOrder();
                    await posmodel.syncAllOrders({orders: [order], throw: true});
                    if (!order.isSynced || !order.getOrderlines()[0].isSynced) {
                        throw new Error("The draft and its first line must be synced.");
                    }
                },
            },
            ProductScreen.addOrderline("Wall Shelf Unit", "1"),
            ProductScreen.addCustomerNote("Product Note"),
            ProductScreen.clickPartnerButton(),
            ProductScreen.clickCustomer("Pos Partner"),
            PosOrderToSaleOrderScreen.clickCreateOrderButton(),
            // Wait until one-shot creation replaces the PoS order.
            ProductScreen.orderIsEmpty(),
            ProductScreen.closePos(),
        ].flat(),
});

registry.category("web_tour.tours").add("PosOrderToSaleOrderValidateTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Whiteboard Pen", "1"),
            ProductScreen.addOrderline("Wall Shelf Unit", "1"),
            ProductScreen.addCustomerNote("Product Note"),
            ProductScreen.clickPartnerButton(),
            ProductScreen.clickCustomer("Pos Partner"),
            ProductScreen.clickPayButton(),
            PaymentScreen.clickPaymentMethod("Customer Account"),
            {
                content: "Simulate a lost connection on the first conversion attempt",
                trigger: ".payment-screen",
                run() {
                    const data = posmodel.data;
                    const call = data.call;
                    data.call = function (model, method, ...args) {
                        if (
                            model === "sale.order" &&
                            method === "create_order_from_pos"
                        ) {
                            data.call = call;
                            throw new ConnectionLostError();
                        }
                        return call.call(this, model, method, ...args);
                    };
                },
            },
            PaymentScreen.clickValidate(),
            Dialog.is({title: "Connection lost"}),
            Dialog.confirm(),
            {
                content: "Stay on payment so the cashier can retry",
                trigger: ".payment-screen",
            },
            PaymentScreen.clickValidate(),
            FeedbackScreen.isShown(),
            {
                content: "Converted order cannot send a POS receipt or edit payment",
                trigger:
                    ".feedback-screen:not(:has(.send-receipt, .edit-order-payment)) " +
                    ".validation:not([disabled])",
            },
            FeedbackScreen.clickNextOrder(),
            ProductScreen.closePos(),
        ].flat(),
});
