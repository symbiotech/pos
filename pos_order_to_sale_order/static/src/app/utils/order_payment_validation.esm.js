/** @odoo-module **/

import {
    getDefaultCreateSaleOrderState,
    getSaleOrderData,
    shouldCreateSaleOrderOnValidate,
} from "@pos_order_to_sale_order/utils/create_sale_order_from_pos.esm";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import {AlertDialog} from "@web/core/confirmation_dialog/confirmation_dialog";
import {serializeDateTime} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";
import {ConnectionLostError} from "@web/core/network/rpc";
import {patch} from "@web/core/utils/patch";

patch(OrderPaymentValidation.prototype, {
    shouldCreateSaleOrderOnValidate() {
        return shouldCreateSaleOrderOnValidate(this.pos.config, this.order);
    },

    async shouldHideValidationBehindFeedbackScreen() {
        if (!this.shouldCreateSaleOrderOnValidate()) {
            return await super.shouldHideValidationBehindFeedbackScreen(...arguments);
        }
        const ui = this.pos.env.services.ui;
        ui.block();
        try {
            if (!(await this.convertSaleOrderFromPos())) {
                return false;
            }
        } finally {
            ui.unblock();
        }
        const order = this.order;
        this.pos.navigate("FeedbackScreen", {
            orderUuid: order.uuid,
            waitFor: this.canPrintReceipt
                ? this.pos.ticketPrinter.printOrderReceipt({order})
                : Promise.resolve(),
        });
    },

    async convertSaleOrderFromPos() {
        const order = this.order;
        const orderState = getDefaultCreateSaleOrderState(this.pos.config);

        // Already converted in this browser session (double Validate).
        if (!order.uiState?.saleOrderConverted) {
            let result = null;
            try {
                result = await this.pos.data.call(
                    "sale.order",
                    "create_order_from_pos",
                    [getSaleOrderData(order), orderState]
                );
            } catch (error) {
                if (error instanceof ConnectionLostError) {
                    this.pos.dialog.add(AlertDialog, {
                        title: _t("Connection lost"),
                        body: _t(
                            "The sale order could not be confirmed. Reconnect and validate again."
                        ),
                    });
                } else {
                    this.handleValidationError(error);
                }
                return false;
            }

            order.uiState.saleOrderConverted = true;
            order.uiState.saleOrderId = result?.sale_order_id;
            order.date_order = serializeDateTime(luxon.DateTime.now());
            order.state = "paid";

            // Drop any prior pending create/write entry without queuing a
            // server delete (there is no pos.order on the server).
            this.pos.removePendingOrder(order);

            // Keep the order in memory for the receipt, but drop IndexedDB so a
            // reload cannot revive it as a pending pos.order.
            await this.pos.forgetConvertedOrderFromIndexedDB(order);
        }

        return true;
    },
});
