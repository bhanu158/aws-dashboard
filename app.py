import os
import datetime
import boto3
from flask import Flask, render_template, request, redirect, url_for, session
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.urandom(24)

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
APP_PASSWORD = os.getenv("APP_PASSWORD", "admin123")

session_config = boto3.session.Session(
    region_name=AWS_REGION,
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
)

ec2_client = session_config.client("ec2")
ce_client = session_config.client("ce")

# ------------------ LOGIN ------------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == APP_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ------------------ DASHBOARD ------------------
@app.route("/dashboard")
def dashboard():
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    # Get EC2 instances
    ec2_data = ec2_client.describe_instances()
    instances = []
    for r in ec2_data["Reservations"]:
        for i in r["Instances"]:
            instances.append({
                "id": i["InstanceId"],
                "state": i["State"]["Name"],
                "type": i["InstanceType"]
            })

    # Get AWS daily billing
    today = datetime.date.today()
    start = today.replace(day=1)
    end = today + datetime.timedelta(days=1)

    cost_data = ce_client.get_cost_and_usage(
        TimePeriod={"Start": str(start), "End": str(end)},
        Granularity="DAILY",
        Metrics=["UnblendedCost"]
    )

    dates = []
    costs = []
    for day in cost_data["ResultsByTime"]:
        dates.append(day["TimePeriod"]["Start"])
        costs.append(float(day["Total"]["UnblendedCost"]["Amount"]))

    # Forecast
    forecast_data = ce_client.get_cost_forecast(
        TimePeriod={"Start": str(today), "End": str(today.replace(day=28))},
        Metric="UNBLENDED_COST",
        Granularity="MONTHLY"
    )
    forecast = forecast_data["ForecastResultsByTime"][0]["MeanValue"]

    return render_template(
        "dashboard.html",
        instances=instances,
        dates=dates,
        costs=costs,
        forecast=forecast
    )

# ------------------ EC2 START/STOP ------------------
@app.route("/ec2/<instance_id>/<action>")
def ec2_action(instance_id, action):
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    if action == "start":
        ec2_client.start_instances(InstanceIds=[instance_id])
    elif action == "stop":
        ec2_client.stop_instances(InstanceIds=[instance_id])
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")

