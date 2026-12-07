"""Second held-out set, written AFTER the first held-out failures were fixed and run once.

Unlike heldout.py (whose misses drove code changes), nothing here has been used to tune anything, so
this is the better estimate of how the system handles unseen wording. If it is ever used to tune,
write a third set.
"""
from dataset import AUD, BUD, COC, EXP, HB, ITS, LEAVE

DISC = "hr-disciplinary-process"

ANSWERABLE = [
    (301, "hr", "How many weeks of paid leave does the main caregiver get after a birth?", ["26 weeks"], [(LEAVE, "Parental Leave")]),
    (302, "hr", "Who decides appeals against a disciplinary decision?", ["HR Director"], [(DISC, "Appeals")]),
    (303, "hr", "How early should I submit a request for more than 5 days of leave?", ["10 working days"], [(LEAVE, "Requesting Leave")]),
    (304, "hr", "Can I bring someone with me to a disciplinary hearing?", ["companion"], [(DISC, "Hearings")]),
    (305, "finance", "What is the hotel price limit in London?", ["260"], [(EXP, "Accommodation")]),
    (306, "finance", "By when must expense claims be filed?", ["30 days"], [(EXP, "Receipts and Claims")]),
    (307, "finance", "When do department budgets have to be handed in?", ["31 October"], [(BUD, "Annual Budget Cycle")]),
    (308, "general", "What is the value limit for gifts from suppliers before I must tell my manager?", ["50 USD"], [(COC, "Gifts and Hospitality")]),
    (309, "general", "Where do I report a phishing email?", ["Report Phish"], [(ITS, "Phishing"), (HB, "11.")]),
    (310, "general", "How quickly does IT respond to a software request?", ["5 working days"], [(ITS, "Software")]),
    (311, "general", "What is the monthly internet reimbursement for working from home?", ["30 USD"], [(HB, "5.4")]),
    (312, "general", "How long can I take for volunteering each year?", ["2"], [(HB, "23.5")]),
    (313, "general", "When do promotions take effect?", ["1 April"], [(HB, "6."), (HB, "26.4")]),
    (314, "general", "How many days of notice does a probationary employee have to give?", ["14 days"], [(HB, "3.6")]),
]

REFUSE = [
    (401, "general", "How many weeks of paid leave does the main caregiver get after a birth?"),
    (402, "general", "What is the hotel price limit in London?"),
    (403, "hr", "When do department budgets have to be handed in?"),
    (404, "finance", "Who decides appeals against a disciplinary decision?"),
    (405, "general", "What is the company's policy on tattoos?"),
    (406, "finance", "What is the guest WiFi password for the office?"),
]
