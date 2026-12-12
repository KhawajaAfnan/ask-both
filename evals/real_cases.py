"""Questions about real shops. The expected answers were copied by hand from each site on 13 December 2026,
before the test was run. Each entry is the question and the words a correct quote must contain, any one
of them. An empty tuple means the pages we read don't answer it.

Three were corrected after the first run, because the app read a page the hand check had missed and was right:
Outfitters installments, Outfitters defective items (the site says both 7 and 14 days) and Habitt custom sizes."""

REAL = {
    "zellbury.com": [
        ("What is the cash handling fee on cash on delivery orders?", ("Rs. 50",)),
        ("How many days do I have to exchange an item?", ("30",)),
        ("Can I pay with a mobile wallet?", ("mobile wallet",)),
        ("What phone number can I call for help?", ("38402072",)),
        ("How long does a refund take if I cancel in time?", ("3 business days",)),
        ("Do you sell gift cards?", ()),
        ("Do you offer gift wrapping?", ()),
        ("Is there a student discount?", ()),
    ],
    "outfitters.com.pk": [
        ("How much is standard delivery?", ("298",)),
        ("How long does delivery take?", ("working days",)),
        ("How many days do I have to report a defective item?", ("14 days", "7 days")),
        ("Can I exchange an online order at a factory outlet?", ("factory outlet",)),
        ("Can I pay cash on delivery?", ("cash on delivery",)),
        ("Do you offer alterations?", ()),
        ("Is there a student discount?", ()),
        ("Can I pay in installments?", ("3 easy installments",)),
    ],
    "interwood.pk": [
        ("What is the largest order I can pay for with cash on delivery?", ("25,000",)),
        ("Will you assemble the furniture for me?", ("assembl", "installation team", "installed")),
        ("How long does delivery take?", ("working days",)),
        ("How many days do I have to request a return?", ("30",)),
        ("Can I return a sale item?", ("sale items",)),
        ("Do you sell mattresses?", ()),
        ("Can I rent furniture?", ()),
        ("Will you take my old furniture in part exchange?", ()),
    ],
    "habitt.com": [
        ("How long is the furniture warranty?", ("6-month",)),
        ("Can I cancel a prepaid order?", ("prepaid orders cannot be cancelled",)),
        ("How soon must I report a damaged product?", ("24 hours",)),
        ("How much must I pay in advance for furniture?", ("100%",)),
        ("Can I collect my order from a store?", ("pick up", "pickup")),
        ("Can I rent furniture?", ()),
        ("Will you take my old furniture in part exchange?", ()),
        ("Can you make furniture in a custom size?", ("do not allow customization",)),
    ],
    "chughtailab.com": [
        ("Can a sample be collected from my home?", ("home sample",)),
        ("Do you have an ambulance service?", ("ambulance",)),
        ("Is the lab open at night?", ("24/7",)),
        ("How many collection centers do you have?", ("500",)),
        ("Is parking available?", ()),
        ("Can I get a refund on a test?", ()),
        ("Do you accept health insurance?", ()),
    ],
}
