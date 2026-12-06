"""Estimates & payments: how estimates, invoices and pay applications are read and checked against each other
(modules-v1). Only the module's description lives here."""
from app.modules.base import Module, Part

MODULE = Module(
    key="payments",
    label="Estimates & payments",
    about="How estimates, invoices and pay applications are read and checked against each other.",
    screens="Estimate and Supporting stages, the settlement figures",
    parts=(
        Part("INVOICE_CONTEXT", "Invoices read with their backup", "An invoice's lines and backup are read from its printed "
             "pages: a quantity-only scope is not money, its total is tied to the backup's printed grand total, and an "
             "estimate counts only when it is the same job."),
        Part("SUMMARY_BLOCK", "Totals from the summary block", "An estimate's totals (RCV, depreciation, ACV, O&P) are "
             "read from its summary block, never from a room's subtotal row.", proof="passed",
             note="Fresh check: 0 wrong numbers in 852 values; the ones it is not sure of are left for a person."),
        Part("PAY_APPS", "Pay applications (G702/G703)", "A pay application is read as one: its category lines are matched "
             "to the estimate's recap by category, and lines that cancel out show as a billing correction.",
             proof="passed", note="Fresh check: 13 of 13 category lines, 3 of 3 corrections, 3 of 3 pay apps told "
             "from invoices."),
        Part("SCOPE_EMBED", "Match by meaning", "Lines that say the same thing in other words are matched (bge-m3 on the "
             "CPU). \"cached\" uses only meanings already worked out.", default="on", choices=("off", "cached", "on")),
    ),
)
