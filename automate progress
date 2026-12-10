#conect to geoportal
from arcgis.gis import GIS
gis = GIS("home")
print("Portal:", gis.url)
print("User:", gis.users.me.username)

#access the survey
SURVEY_ITEM_ID = "4b95fe1a695f42e18c7e733e38cb1079"
survey = gis.content.get(SURVEY_ITEM_ID)
print(survey.title, "|", survey.type)

#access the feature service
svc = survey.related_items("Survey2Service", "forward")[0]
layer = svc.layers[0]
print("Layer URL:", svc.url)

#check the available firels
print([f["name"] for f in layer.properties.fields])

#retrieve the data
df = layer.query(
    where="1=1",
    out_fields="*",
    as_df=True
)
print(len(df), "records")
df.head()

import os, smtplib
import pandas as pd
from datetime import datetime, timezone
from email.message import EmailMessage

#setting---------need to check again!!!!!!
F_ID     = "globalid"
F_PARCEL = "pruning_status"
F_STATUS = "pruning_status"
F_DATE   = "report_date"
F_USER   = "created_user"
F_USE    = "parcel_use"
AUTHORITY_EMAILS = ["Youremail@example.org"]   ## put real email here ## 
DRY_RUN   = True
SMTP_HOST = ""
SMTP_PORT = 587
SMTP_USER = ""
SMTP_PASS = ""
SENDER    = "vineyard-monitor@example.org"  ## put real email here ## 


# must match the choice names in the form
PROPER, UNPRUNED_Y1, DRIESCHE, INFESTED, FALLOW, ALT_USE = (
    "proper", "unpruned_y1", "driesche", "infested", "fallow", "alt_use")
UNPRUNED = (UNPRUNED_Y1, DRIESCHE)
ALERTS = ("ALERT_IMMEDIATE", "ALERT_DRIESCHE", "ALERT_MONITOR")

def to_dt(v):
    if v is None or (not isinstance(v, (list, dict)) and pd.isna(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime().replace(tzinfo=None)
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).replace(tzinfo=None)
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d")
    except ValueError:
        return None

def map_status(v):
    if v is None or pd.isna(v):
        return None
    if v in STATUS_MAP:
        return STATUS_MAP[v]
    if v in (PROPER, UNPRUNED_Y1, DRIESCHE, INFESTED, FALLOW, ALT_USE):
        return v
    unknown_values.add(v)
    return None

#rules
def decide_status(records):
    records = sorted((r for r in records if r[0] is not None), key=lambda r: r[0])
    if not records:
        return None, "NO_DATA"
    last_dt, last_status = records[-1]
    if last_status == INFESTED:
        return INFESTED, "ALERT_IMMEDIATE"
    if last_status in (PROPER, FALLOW, ALT_USE):
        return last_status, "NONE"
    if last_status in UNPRUNED:
        years = {d.year for d, s in records if s in UNPRUNED}
        if last_status == DRIESCHE or (last_dt.year - 1) in years:
            return DRIESCHE, "ALERT_DRIESCHE"
        return UNPRUNED_Y1, "ALERT_MONITOR"
    return last_status, "NONE"

def add_alerts(df):
    statuses, alerts = [], []
    for _, row in df.iterrows():
        this_dt = to_dt(row[F_DATE])
        parcel = row[F_PARCEL] if F_PARCEL in df.columns else None
        if parcel is None or pd.isna(parcel) or parcel == "":
            recs = [(this_dt, row[F_STATUS])]
        else:
            same = df[df[F_PARCEL] == parcel]
            recs = []
            for _, r in same.iterrows():
                d = to_dt(r[F_DATE])
                if d is not None and this_dt is not None and d <= this_dt:
                    recs.append((d, r[F_STATUS]))
        s, a = decide_status(recs)
        statuses.append(s)
        alerts.append(a)
    df["status_calc"] = statuses
    df["alert_calc"] = alerts
    df["check_flag"] = flags
    if unknown_values:
        print(" unmapped status values:", unknown_values)
    return df

#create email
def make_email(row):
    msg = EmailMessage()
    msg["From"] = SENDER
    msg["To"] = ", ".join(AUTHORITY_EMAILS)
    msg["Subject"] = "[%s] Vineyard report %s" % (row["alert_calc"], row.get(F_PARCEL))
    msg.set_content(
        "A new report was submitted.\n\nParcel: %s\nStatus: %s\nAlert: %s\nSubmitted by: %s\nDate: %s\n"
        % (row.get(F_PARCEL), row["status_calc"], row["alert_calc"], row.get(F_USER), row.get(F_DATE)))
    return msg

def send(msg):
    if DRY_RUN or not SMTP_HOST:
        print("[DRY RUN] email content:")
        print("Subject:", msg["Subject"], "| To:", msg["To"])
        print(msg.get_content())
        return
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.starttls()
        if SMTP_USER:
            s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)
    print("sent:", msg["Subject"])
