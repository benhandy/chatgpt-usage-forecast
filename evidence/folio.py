"""Private source evidence for a single itemized statement. Never serialize raw cells."""
from dataclasses import dataclass, field as factory
import re

from .charges import COST, CURRENCY, ID


@dataclass
class Document:
    fields: list[tuple[str, str, str]] = factory(default_factory=list)
    lines: list[dict[str, tuple[str, str]]] = factory(default_factory=list)
    disputes: list[tuple[str, str, str]] = factory(default_factory=list)


def key(text):
    return re.sub(r'[ ._#()/-]', '', text.lower()) if text.isascii() else ''


def _aliases(**groups):
    return {name: role for role, names in groups.items() for name in names.split()}


_FIELDS = _aliases(
    issuer='issuedby supplier vendor provider issuer seller from',
    customer='billto billedto customer client buyer',
    invoice='invoice invoicenumber invoiceno currentinvoice currentinvoicenumber',
    internal='invoiceid internalinvoiceid',
    account='billingaccountnumber accountid accountnumber billingaccountid accountno billingaccount',
    reference='previousinvoicenumber jobnumber purchaseordernumber deliveryreference customerpo projectcode ordernumber po purchaseorder originalinvoice',
    issued='issuedate invoicedate issuedon dateissued',
    due_date='paymentduedate duedate payby',
    currency=' '.join(CURRENCY),
    workspace='workspace workspaceid',
    start='serviceperiodstart servicestart',
    end='serviceperiodendinclusive serviceendinclusive',
    prior='openingbalance priorbalance balancebroughtforward previousbalance balanceforward beginningbalance',
    paid='paymentcreditsubtract lesspaymentsapplied lesspaidtodate lesspaymentreceived lesspayments paymentsreceived paymentreceived paymentsapplied',
    subtotal='subtotal invoicesubtotal currentitemssubtotal currentchargessubtotal newcharges currentcharges totalcurrentcharges',
    payable='totalpayable balancedue totaldue amountdue amountpayable netdue totalamountdue',
    dispute='disputeditemincludedinsubtotal disputedincludedinsubtotal',
)
_COLUMNS = _aliases(
    amount=' '.join((COST - {'listcost','listprice','gross','grossamount','grosscost','value'}) |
                    set('totalcharge freightamount extension currentamount netcharge feeamount linevalue itemamount postedamount extendedfee linenet subtotalforline billedvalue extended lineextension'.split())),
    qty='quantity qty count units unitsbilled visitsorunits billableunits quantitybilled',
    rate='feeperunit unitprice unitcharge rateperunit unittariff rateeach priceperunit contractunitprice perunit unitcost unitfee each unitrate rate priceeach',
    basis='per ratebasis pricebasis',
    line='line ticketentry ' + ' '.join(ID),
    description='operation plantorservice movement installationitem functionitem scope productionservice workperformed deliverable equipmentorservice productorservice labactivity exhibitservice postingnarrative servicecategory workpackage provision fabricationdetail item description service product sku resource model task activity article workload productname servicedescription itemdescription',
)


def field(label):
    return _FIELDS.get(key(label), '')


def column(label):
    return _COLUMNS.get(key(label), field(label))
