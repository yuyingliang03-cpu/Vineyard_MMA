#conect to geoportal
from arcgis.gis import GIS
gis = GIS("home")
print("Portal:", gis.url, "| User:", gis.users.me.username)


##layers reading##
SURVEY_ITEM_ID = "4b95fe1a695f42e18c7e733e38cb1079"
ALKIS_TITLE = "ALKIS_study_area_final"

layer = gis.content.get(SURVEY_ITEM_ID).related_items("Survey2Service", "forward")[0].layers[0]
hits = gis.content.search('title:"%s"' % ALKIS_TITLE, item_type="Feature Service")
assert hits, "ALKIS layer not found: check ALKIS_TITLE"
alkis_layer = hits[0].layers[0]

df = layer.query(where="1=1", out_fields="*", as_df=True)
alk = alkis_layer.query(where="1=1", out_fields="flstkennz,gemarkung,flurstnr,lagebeztxt",
                        return_geometry=False, as_df=True).drop_duplicates("flstkennz").set_index("flstkennz")
print(len(df), "survey records |", len(alk), "ALKIS parcels")
print({f["name"]: f["type"] for f in layer.properties.fields if f["name"] in ("processed", "alert")})


##internet connection test
import socket
HOST, PORT = "imm-smtp.hs-karlsruhe.de", 25
try:
    socket.create_connection((HOST,PORT), timeout=8).close()
    print("Connected!")
except Exception as e:
    print("Disconnected.", e)


##email object
import smtplib
import pandas as pd
from email.message import EmailMessage

HOST, PORT = "imm-smtp.hs-karlsruhe.de", 25
USER = ""
SENDER = "liyu1006@h-ka.de"
TO = "yuying@dcgs.de"
##if not working we need to use a school email also

m = EmailMessage()
m["From"], m["To"], m["Subject"] = SENDER, TO, "Test from note book"
m.set_content("If you read this, sending part is working.")

Conn = smtplib.SMTP_SSL if PORT == 465 else smtplib.SMTP
with Conn(HOST, PORT, timeout=20) as s:
    s.ehlo()
    if Conn is smtplib.SMTP and s.has_extn("starttls"):
        s.starttls()
        s.ehlo()
    if USER:
        s.login(USER, getpass.getpass("SMTP password: "))
    s.send_message(m)
print("sent")
## !!!! if it's working, change or OBJECT into - STMP["object"] !!!! ##



##position setting##
F_PARCEL, F_STATUS, F_DATE = "parcel_id", "pruning_status", "report_date"
F_USER, F_ROLE, F_USE, F_ID = "created_user", "is_authority", "parcel_use", "globalid"
AUTHORITY_EMAILS = ["authority@example.org"]
USER_EMAILS = {}
SEND_EMAIL = False                # False = email print only
WRITE_BACK = False                # True = writ back "processed / alert" to the report layer
DONE = 1                          # processed's "done" value（text need to change to "yes"）
SMTP = dict(host="", port=587, user="", password="", sender="vineyard-monitor@example.org")

CODE = {"pruned": "proper", "unpruned_1y": "unpruned_y1", "unpruned_2y": "driesche",
        "fallow_removed": "fallow", "fallow_other_use": "alt_use", "new_status": "new_status"}
ALERT = {"unpruned_y1": "ALERT_MONITOR", "driesche": "ALERT_DRIESCHE", "new_status": "ALERT_REVIEW"}



##rules setting
def current_status(hist):
    d, s = hist[-1]
    if s == "unpruned_y1" and any(c in ("unpruned_y1", "driesche") and x.year == d.year - 1 for x, c in hist):
        return "driesche"
    return s

df = df.sort_values(F_DATE)
df["code"] = df[F_STATUS].map(CODE)
df["role"] = df[F_ROLE].astype(str).str.lower().isin(["yes", "true", "1"]).map({True: "authority", False: "winegrower"})
calc = {}
for _, g in df.groupby(df[F_PARCEL].fillna(df[F_ID])):
    hist, prev = [], None
    for i, r in g.iterrows():
        hist.append((r[F_DATE], r["code"]))
        calc[i] = (current_status(hist), prev)
        prev = calc[i][0]
df["status_calc"] = [calc[i][0] for i in df.index]
df["prev_status"] = [calc[i][1] for i in df.index]


##recipinets and email setting
def email_of(user):
    if user in USER_EMAILS:
        return USER_EMAILS[user]
    try:
        return gis.users.get(user).email
    except Exception:
        return None

#notice Grower after Authority submitted；notice Authority after Growers submitted
def recipients(r):
    if r["role"] == "authority":
        users = df[(df[F_PARCEL] == r[F_PARCEL]) & (df["role"] == "winegrower")][F_USER].dropna().unique()
        mails = sorted({m for m in map(email_of, users) if m})
        if mails:
            return mails
    return AUTHORITY_EMAILS

def send(to, subject, body):
    real = SEND_EMAIL and SMTP["host"]
    if real:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = SMTP["sender"], ", ".join(to), subject
        m.set_content(body)
        with smtplib.SMTP(SMTP["host"], SMTP["port"]) as s:
            s.starttls()
            if SMTP["user"]:
                s.login(SMTP["user"], SMTP["password"])
            s.send_message(m)
    print("[%s] To: %s | %s\n%s\n" % ("SENT" if real else "DRY RUN", ", ".join(to), subject, body))



##new record soving & email sending
new = df[~df["processed"].eq(DONE).fillna(False).astype(bool)]
updates = []
for i, r in new.iterrows():
    alert = ALERT.get(r["status_calc"], "NONE")
    changed = pd.notna(r["prev_status"]) and r["prev_status"] != r["status_calc"]
    if alert != "NONE" or changed:
        p = r[F_PARCEL]
        a = alk.loc[p] if p in alk.index else None
        flags = ([] if a is not None else ["NOT_IN_ALKIS"]) + \
                ([] if str(r[F_USE]).startswith("Rebfläche") else ["LANDUSE_NOT_VINEYARD"])
        body = ("Parcel: %s\nLocation: %s %s, %s\nStatus: %s -> %s\nAlert: %s\nCheck: %s\n"
                "Reported by: %s (%s) on %s\nNote: %s"
                % (p, a["gemarkung"] if a is not None else "-", a["lagebeztxt"] if a is not None else "",
                   r["gemarkung"], r["prev_status"] if pd.notna(r["prev_status"]) else "(first report)",
                   r["status_calc"], alert, ", ".join(flags) or "OK",
                   r[F_USER], r["role"], r[F_DATE], r["note"] if pd.notna(r["note"]) else ""))
        send(recipients(r), "[%s] Parcel %s: status %s" % (alert if alert != "NONE" else "STATUS CHANGE", p, r["status_calc"]), body)
    updates.append({"attributes": {layer.properties.objectIdField: int(r["objectid"]), "processed": DONE, "alert": alert}})

print(len(new), "new records,", len(updates), "to mark as processed")
if WRITE_BACK and updates:
    res = layer.edit_features(updates=updates)
    print(sum(x["success"] for x in res["updateResults"]), "records written back")
