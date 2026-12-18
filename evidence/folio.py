"""Private source evidence for a single itemized statement. Never serialize raw cells."""
from dataclasses import dataclass, field as factory
import re

from .charges import COST, CURRENCY, ID


@dataclass
class Document:
    register: bool = False
    receipts: list[tuple[str, str]] = factory(default_factory=list)
    dispute_ids: list[tuple[str, str, str]] = factory(default_factory=list)
    fields: list[tuple[str, str, str]] = factory(default_factory=list)
    lines: list[dict[str, tuple[str, str]]] = factory(default_factory=list)
    disputes: list[tuple[str, str, str]] = factory(default_factory=list)


def key(text):
    return re.sub(r'[ ._#()/-]', '', text.lower()) if text.isascii() else ''


def _aliases(**groups):
    return {name: role for role, names in groups.items() for name in names.split()}


_FIELDS = _aliases(
    issuer='company issuedby supplier vendor provider issuer seller from',
    customer='billto billedto customer client buyer',
    invoice='billnumber billno statement statementnumber statementno documentno batchinvoice taxinvoice taxinvoiceno quarterlyinvoice invoice invoicenumber invoiceno currentinvoice currentinvoicenumber',
    internal='invoiceid internalinvoiceid',
    account='account billingaccountnumber accountid accountnumber billingaccountid accountno billingaccount',
    revision='revision',
    reference='engagement trackingid workorder poreference previousinvoicenumber jobnumber purchaseordernumber deliveryreference customerpo projectcode ordernumber po purchaseorder originalinvoice',
    issued='issued date issuedate invoicedate issuedon dateissued',
    due_date='paymentduedate duedate payby',
    currency='isocurrency amountsin billcurrency ratesin pricingcurrency ' + ' '.join(CURRENCY),
    workspace='tenant workspace workspaceid',
    start='serviceperiodstart servicestart',
    end='serviceperiodendinclusive serviceendinclusive',
    prior='carryforward carryover pastdue openingbalance priorbalance balancebroughtforward previousbalance balanceforward beginningbalance',
    paid='paid payment amountpaid paidtodate receipts payments paymentcreditsubtract lesspaymentsapplied lesspaidtodate lesspaymentreceived lesspayments paymentsreceived paymentreceived paymentsapplied',
    subtotal='nettotal subtotal invoicesubtotal currentitemssubtotal currentchargessubtotal newcharges currentcharges totalcurrentcharges',
    billed='invoicetotal',
    tax='tax salestax',
    shipping='shipping shippingcharge',
    discount='discount',
    promotion='promotionalcredit',
    payable='outstanding closingbalance remainingdue totalpayable balancedue totaldue amountdue amountpayable netdue totalamountdue',
    period='period billingmonth serviceperiod term',
    expected='expecteditemcount',
    dispute='disputeditemincluded disputeditemincludedinsubtotal disputedincludedinsubtotal',
)
_COLUMNS = _aliases(
    amount=' '.join((COST - {'listcost','listprice','gross','grossamount','grosscost','value'}) |
                    set('totalprice extendedprice totalcharge freightamount extension currentamount netcharge feeamount linevalue itemamount postedamount extendedfee linenet subtotalforline billedvalue extended lineextension'.split())),
    qty='gbmonths licensecount seats blocks quantity qty count units unitsbilled visitsorunits billableunits quantitybilled',
    rate='unitvalue price dealerprice priceperblock feeperunit unitprice unitcharge rateperunit unittariff rateeach priceperunit contractunitprice perunit unitcost unitfee each unitrate rate priceeach',
    asset='node part',
    basis='per ratebasis pricebasis',
    line='line pos jobid ticketentry ' + ' '.join(ID),
    description='usagetype details caption supply meter gpusku index license entitlement vault subscription workstream operation plantorservice movement installationitem functionitem scope productionservice workperformed deliverable equipmentorservice productorservice labactivity exhibitservice postingnarrative servicecategory workpackage provision fabricationdetail item description service product sku resource model task activity article workload productname servicedescription itemdescription',
)


def field(label):
    localized = {'rechnung':'invoice','währung':'currency','kunde':'customer','rechnungsbetrag':'subtotal',
                 'vortrag':'prior','zahlungen':'paid','offener betrag':'payable'}
    return localized.get(label.lower()) or _FIELDS.get(key(label), '')


def column(label):
    return _COLUMNS.get(key(label), field(label))
