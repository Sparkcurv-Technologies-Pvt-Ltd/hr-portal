"""Company policy wording for the rules the portal applies: (title, category, content, icon, sort_order)."""

LEAVE = ("Leave Policy", "Leave", """Casual Leave: 12 days per calendar year
Sick Leave: 12 days per calendar year
Marriage Leave: number of days as decided by the Management
Loss of Pay (LOP): available when paid leave is exhausted. Salary is deducted for each LOP day.

New joiners
Casual and Sick Leave each: 1 day for every month after the joining month, plus 1 day for the joining month if you join on or before the 15th, or half a day if you join later.
Example: joining 1-15 June gives 7 days each; joining 16-30 June gives 6.5 days each.

Using leave
Half-day leave can be applied by all employees.
There is no monthly limit. You can apply up to your available balance; days waiting for approval are already counted.
Weekends (Saturday and Sunday) and public holidays are not counted as leave days.
You can cancel a request while it is pending.
Balances are renewed every January. Unused Casual and Sick Leave do not carry forward.""", "calendar", 1)

PERMISSION = ("Permission Hours", "Permission", """Monthly allowance: 2 hours
The 2 hours can be taken at once or in parts (30 minutes, 1 hour, 1 hour 30 minutes or 2 hours).
Permission needs approval and a valid reason.
Unused permission hours do not carry forward to the next month.""", "hourglass", 5)

WFH = ("Work From Home", "WFH", """Apply for each date in the portal under Work From Home.
WFH cannot be requested for weekends or public holidays.
The number of WFH days allowed in a month is set for each employee by the Admin.
WFH needs approval before the day. You can cancel a request while it is pending.""", "article", 3)

APPROVAL = ("Request Approval", "Approval", """Applies to Leave, Permission and Work From Home.

Step 1: your Reporting Manager approves or rejects the request.
Step 2: an Admin gives the final approval. The request stays pending until then.

A rejection by the Reporting Manager is final.
A request goes straight to an Admin if you have no Reporting Manager, your Reporting Manager is an Admin, or it is above your manager's approval limit.
In the portal, your requests are visible only to you, your Reporting Manager and Admins.""", "article", 8)

RULE_POLICIES = (LEAVE, PERMISSION, WFH, APPROVAL)
