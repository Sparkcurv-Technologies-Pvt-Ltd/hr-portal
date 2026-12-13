"""Company policy wording for the rules the portal applies: (title, category, content, icon, sort_order)."""

LEAVE = ("Leave Policy", "Leave", """Earned Leave (EL): 12 days per year, credited on joining for the first year, then on each work anniversary. It does not lapse on 31 December: unused EL carries forward, up to 45 days. EL above 45 days on 31 December is paid in cash at your daily wage rate. EL is also used for late coming (see Late Coming).
Sick Leave (SL): 12 days per calendar year
Government holidays: 12 days per year, as per the annual holiday calendar
Maternity Leave: as per applicable law
Paternity Leave: up to 5 working days, continuous
Bereavement Leave: up to 5 working days, continuous
Marriage Leave: number of days as decided by the Management
Loss of Pay (LOP): available when paid leave is exhausted. Salary is deducted for each LOP day.

New joiners
Sick Leave: 1 day for every month after the joining month, plus 1 day for the joining month if you join on or before the 15th, or half a day if you join later.

Using leave
Half-day leave can be applied by all employees.
There is no monthly limit. For Earned, Sick and Marriage Leave you can apply up to your available balance; days waiting for approval are already counted.
Weekends (Saturday and Sunday) and public holidays are not counted as leave days.
You can cancel a request while it is pending.
Unused Sick Leave does not carry forward; it is renewed every January.""", "calendar", 1)

PERMISSION = ("Permission Hours", "Permission", """Monthly allowance: 2 hours
The 2 hours can be taken at once or in parts (30 minutes, 1 hour, 1 hour 30 minutes or 2 hours).
You choose the time. Apply before you take it, with a valid reason.
Approval: your Team Lead (Reporting Manager) first, then an Admin.
Unused permission hours do not carry forward to the next month.""", "hourglass", 5)

WFH = ("Work From Home", "WFH", """Apply for each date in the portal under Work From Home.
WFH cannot be requested for weekends or public holidays.
The number of WFH days allowed in a month is set for each employee by the Admin.
WFH needs approval before the day. You can cancel a request while it is pending.""", "article", 3)

APPROVAL = ("Request Approval", "Approval", """Applies to Leave, Permission and Work From Home.

Step 1: your Reporting Manager approves or rejects the request.
Step 2: an Admin gives the final approval. The request stays pending until then.

Maternity, Paternity and Bereavement Leave: the final approval is given by an Admin.
A rejection by the Reporting Manager is final.
A request goes straight to an Admin if you have no Reporting Manager, your Reporting Manager is an Admin, or it is above your manager's approval limit.
In the portal, your requests are visible only to you, your Reporting Manager and Admins.""", "article", 8)

WORKING_HOURS = ("Working Hours", "Attendance", """Timings
Reporting time (in office and ready): 9:15 AM
Login / office start: 9:30 AM
Daily stand-up with Team Lead: 9:30 AM to 9:45 AM
Work starts: 9:45 AM
Logout / office end: 5:30 PM
Lunch break: 30 minutes
Short break: 15 minutes
Total break time: 45 minutes, included within the 9:30 AM to 5:30 PM office hours

Rules
1. Every employee must be in the office and ready by 9:15 AM.
2. The daily stand-up with the Team Lead starts at 9:30 AM and lasts 15 minutes. Attendance is compulsory. The only exceptions are approved leave or approved permission.
3. Regular work begins at 9:45 AM, after the stand-up.
4. The 45 minutes of breaks (30 minutes lunch and 15 minutes short break) fall within the login-to-logout time. They are not added after 5:30 PM. Breaks have no fixed time: you take them whenever it suits your work, and the Team Lead makes sure the team is always covered.
5. Every employee gets at least one full day off each week, as set in the Company's working calendar.

Attendance in the portal
Working day: 8 hours from Login to Logout, and the 45 minutes of breaks are part of those 8 hours. Do not pause the timer for lunch or the short break.
Pauses (travel/away) are not counted toward the 8 hours.
Half-day leave: 4 hours.
Logging out before completing 8 hours marks a 'Short Day'. Every 3 short days deducts 0.5 day Earned Leave, or half a day of salary if no Earned Leave is left. Use Emergency Logout only for genuine emergencies; your manager is notified.""", "clock", 2)

LATE_COMING = ("Late Coming", "Attendance", """1. A login after 9:30 AM is late coming. Reporting between 9:15 AM and 9:30 AM is not late coming, but stand-up attendance at 9:30 AM remains compulsory.
2. The late-coming time of each employee is added up for each calendar month.
3. When the total reaches 2 hours, it is taken as a half day of Earned Leave (EL). Only complete blocks of 2 hours are counted. Any balance below 2 hours does not carry forward to the next month.
4. If the employee has no EL balance, the Company deducts pay only for the actual time lost, calculated pro rata. Late coming does not result in any larger deduction.

In the portal
The EL or pay deduction is applied automatically after the month ends. Approved permission on the same day reduces the late time, and with a morning half-day leave, late time is counted from 1:30 PM.""", "clock", 2)

RULE_POLICIES = (LEAVE, WORKING_HOURS, LATE_COMING, PERMISSION, WFH, APPROVAL)
