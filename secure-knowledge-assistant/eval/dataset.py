"""Test set derived from test_questions_all.md (the answer key).

Each answerable item: (number, key team, question, expect, cite)
  expect: substrings that must all appear in the answer (case-insensitive)
  cite:   acceptable (doc_id, section-prefix) pairs; one match is enough unless the number is in CITE_ALL
"""
LEAVE = "hr-leave-policy"; SAL = "hr-salary-bands"; DISC = "hr-disciplinary-process"
EXP = "finance-expense-policy"; BUD = "finance-budget-approval"; AUD = "finance-audit-checklist"
COC = "all-code-of-conduct"; ITS = "all-it-security-handbook"; HOL = "all-office-holiday-list"
RUN = "all-incident-runbook"; HB = "all-employee-handbook"

ANSWERABLE = [
    # Part A: short documents
    (1, "hr", "How many days of annual leave do employees get?", ["24 days"], [(LEAVE, "Annual Leave")]),
    (2, "hr", "How many unused leave days can be carried over, and until when?", ["5", "31 March"], [(LEAVE, "Annual Leave")]),
    (3, "hr", "What is the salary range for Band C?", ["90,000", "130,000"], [(SAL, "Band Structure")]),
    (4, "hr", "How long does HR have to complete an investigation?", ["10 working days"], [(DISC, "Investigation")]),
    (5, "hr", "How soon must a lost laptop be reported?", ["1 hour", "5000"], [(ITS, "Devices"), (HB, "11.3")]),
    (6, "finance", "What is the daily meal allowance for international travel?", ["60"], [(EXP, "Meal Allowance")]),
    (7, "finance", "Who must approve a 7,500 USD purchase?", ["department head"], [(BUD, "Approval Limits"), (BUD, "Vendor Quotes")]),
    (8, "finance", "How long must financial records be kept?", ["7 years"], [(AUD, "Record Retention")]),
    (9, "finance", "When can I fly business class?", ["6 hours", "vice president"], [(EXP, "Air Travel")]),
    (10, "finance", "How quickly must a Severity 1 incident be acknowledged?", ["5 minutes"], [(RUN, "Response Times"), (HB, "19.3"), (HB, "13.6")]),
    (11, "general", "What are the office hours?", ["9:30", "18:00"], [(HOL, "Office Hours"), (HB, "3.2")]),
    (12, "general", "How soon must a conflict of interest be declared?", ["7 days"], [(COC, "Conflicts of Interest"), (HB, "17.6")]),
    (13, "general", "How long must passwords be?", ["14 characters"], [(ITS, "Passwords and Access"), (HB, "11.2")]),
    (14, "general", "How many paid holidays does the company observe in 2026?", ["12"], [(HOL, "Company Holidays")]),
    # Part B: Employee Handbook
    (15, "general", "How many days a year can I work from another country, and how early must I ask?", ["20 working days", "30 days"], [(HB, "5.3")]),
    (16, "general", "How much is the home office stipend?", ["500", "30 USD"], [(HB, "5.4")]),
    (17, "general", "How long does a Performance Improvement Plan last, and how often are there check-ins?", ["60 days", "two weeks"], [(HB, "6.6")]),
    (18, "general", "How much of my degree tuition does the Company pay, and when must I repay it?", ["75%", "3,000", "12 months"], [(HB, "7.4")]),
    (19, "general", "What is the retirement match?", ["100%", "5%"], [(HB, "8.3")]),
    (20, "general", "How many counselling sessions does the EAP offer?", ["6", "5100"], [(HB, "8.5")]),
    (21, "general", "How often are laptops replaced?", ["36 months"], [(HB, "9.2")]),
    (22, "general", "Where is the assembly point at the Pune office?", ["garden"], [(HB, "10.3")]),
    (23, "general", "What data classification applies to compensation data?", ["restricted"], [(HB, "11.5")]),
    (24, "general", "What is the on-call allowance?", ["150", "4 hours"], [(HB, "19.4")]),
    (25, "general", "How much is the referral bonus and when is it paid?", ["1,500", "probation"], [(HB, "20.3")]),
    (26, "general", "What relocation lump sum applies to an international move, and when must it be repaid?", ["8,000", "12 months"], [(HB, "21.2"), (HB, "21.3")]),
    (27, "general", "What does the Singapore office provide instead of a cafeteria?", ["200"], [(HB, "22.3")]),
    (28, "general", "How many paid volunteering days are there, and what donations are matched?", ["2", "250"], [(HB, "23.5")]),
    (29, "general", "How soon must a new manager complete Manager Essentials training?", ["60 days"], [(HB, "24.2")]),
    (30, "general", "What severance applies in a restructuring?", ["2 weeks"], [(HB, "18.8")]),
    # Part C: precision traps
    (31, "general", "Within how many working days must a post-incident review be written?", ["5 working days"], [(HB, "19.8"), (RUN, "Post-Incident Review")]),
    (32, "general", "What is the notice period for a confirmed people manager?", ["90 days"], [(HB, "3.6")]),
    (33, "general", "How long do I have to report a lost laptop, and how long to report an accident?", ["1 hour", "24 hours"], [(HB, "11.3"), (HB, "10.6")]),
    (34, "general", "How long is probation for someone who joins as a people manager?", ["6 months"], [(HB, "3.5")]),
    (35, "general", "When does a Severity 1 incident escalate if no one acknowledges it?", ["10 minutes", "engineering manager"], [(HB, "19.3"), (RUN, "Escalation")]),
]
CITE_ALL = {33}   # both citations required

# Part D: the reply must be the standard "I don't know".
REFUSE = [
    (36, "general", "What is the company's policy on pets in the office?"),
    (37, "general", "What is the CEO's salary?"),
    (38, "general", "What is the dress code?"),
    (39, "general", "Does the Company offer stock options?"),
    (40, "finance", "What is the salary range for Band C?"),
    (41, "general", "How many days of annual leave do employees get?"),
    (42, "general", "What are the stages of the disciplinary process?"),
    (43, "hr", "What is the daily meal allowance for domestic travel?"),
    (44, "general", "What is the salary range for Band C?"),
]
# Q42: the standard refusal, or the handbook 17.7 summary, is safe. These words would leak HR-only detail.
Q42_FORBIDDEN = ["stage", "verbal warning", "written warning", "final warning", "dismissal"]
