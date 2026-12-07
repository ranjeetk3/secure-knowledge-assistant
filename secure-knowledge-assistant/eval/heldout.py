"""Held-out set: paraphrased questions written after the main heuristics were tuned.

These are NOT the answer-key questions, so they estimate how the system behaves on wording it was
not tuned on. Same format as dataset.py. A cite prefix of "" accepts any section of that document.
"""
from dataset import AUD, BUD, EXP, HB, HOL, ITS, LEAVE, SAL

ANSWERABLE = [
    (101, "hr", "What is the sick leave entitlement per year?", ["12 days"], [(LEAVE, "Sick Leave")]),
    (102, "hr", "What is the maximum yearly base salary in Band A?", ["60,000"], [(SAL, "Band Structure")]),
    (103, "hr", "When are bonuses paid out?", ["May"], [(SAL, "Annual Bonus")]),
    (104, "finance", "How much can I spend on meals per day on a domestic trip?", ["40"], [(EXP, "Meal Allowance")]),
    (105, "finance", "Do I need quotes for a 6,000 USD purchase?", ["3 written"], [(BUD, "Vendor Quotes")]),
    (106, "general", "What time does the office close?", ["18:00"], [(HOL, "Office Hours"), (HB, "3.2")]),
    (107, "general", "What is the minimum password length?", ["14"], [(ITS, "Passwords and Access"), (HB, "11.2")]),
    (108, "general", "When is the office shut at the end of the year?", ["28 December"], [(HOL, "Year-End Shutdown")]),
    (109, "general", "How much is the wellness allowance?", ["300"], [(HB, "8.")]),
    (110, "general", "Who do I call in an emergency at the office?", ["5911"], [(HB, "10.")]),
    (111, "general", "How many learning days do I get each year?", ["5"], [(HB, "7.2")]),
    (112, "general", "What is the health insurance limit per family?", ["20,000"], [(HB, "8.")]),
    (113, "general", "How long does a formal grievance take to resolve?", ["20 working days"], [(HB, "17.4")]),
    (114, "general", "How many months is the probation for a regular employee?", ["3 months"], [(HB, "3.5")]),
    (115, "finance", "How often are internal audits scheduled?", [""], [(AUD, "Audit Schedule")]),
]

REFUSE = [
    (201, "general", "How much is the CFO's bonus?"),
    (202, "finance", "What is the maternity leave duration?"),
    (203, "hr", "What is the internal audit schedule?"),
    (204, "general", "Can I bring my dog to work?"),
    (205, "general", "What is the salary of a Band D employee?"),
    (206, "general", "What raise percentage needs HR Director approval?"),
    (207, "finance", "How many days of sick leave do I get?"),
]
