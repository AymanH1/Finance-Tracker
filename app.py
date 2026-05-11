from flask import Flask, render_template, redirect, url_for, request, session, flash
import sqlite3
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import datetime
import calendar
import io
import base64
import re

app = Flask(__name__)
app.secret_key = "iambuildingashitwebsite"


def db():
    conn = sqlite3.connect("info.db")
    conn.row_factory = sqlite3.Row
    return conn


def logged_in():
    return "user_id" in session


def tax(s):
    s = float(s)
    t = 0
    if s > 125140:
        t += (s - 125140) * 0.45
        s = 125140
    if s > 50270:
        t += (s - 50270) * 0.40
        s = 50270
    if s > 12570:
        t += (s - 12570) * 0.20
    return t


def ni(s):
    s = float(s)
    n = 0
    if s > 50270:
        n += (s - 50270) * 0.02
        s = 50270
    if s > 12570:
        n += (s - 12570) * 0.08
    return n


def net(s):
    return s - tax(s) - ni(s)


def user_data():
    conn = db()
    u = conn.execute(
        "SELECT salary, username, savings_wallet FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()
    conn.close()
    if not u:
        return 0, None, 0
    return u["salary"] or 0, u["username"], u["savings_wallet"] or 0


def _base_graph(months, values, title):
    fig, ax = plt.subplots()
    fig.patch.set_alpha(0)
    ax.set_facecolor("none")
    ax.plot(months, values, marker="o", color="white")
    ax.set_xlabel("Month", color="white")
    ax.set_ylabel("Money (£)", color="white")
    ax.set_title(title, color="white")
    ax.tick_params(colors="white")
    for spine in ax.spines.values():
        spine.set_color("white")
    plt.tight_layout()
    img = io.BytesIO()
    plt.savefig(img, format="png", transparent=True, bbox_inches="tight")
    img.seek(0)
    plt.clf()
    plt.close("all")
    return base64.b64encode(img.getvalue()).decode()


def _monthly_totals(data, field):
    month_map = {int(r["month"]): r for r in data}
    months = [calendar.month_abbr[i] for i in range(1, 13)]
    values = [float(month_map[i][field]) if i in month_map else 0.0 for i in range(1, 13)]
    return months, values


def build_graph(uid, year):
    conn = db()
    data = conn.execute("""
        SELECT month,
               COALESCE(SUM(wants), 0) AS wants,
               COALESCE(SUM(needs), 0) AS needs
        FROM transactions
        WHERE user_id = ? AND year = ?
        GROUP BY month
    """, (uid, year)).fetchall()
    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE user_id = ?", (uid,)
    ).fetchone()["total"]
    conn.close()
    month_map = {int(r["month"]): r for r in data}
    months = [calendar.month_abbr[i] for i in range(1, 13)]
    values = [
        float(month_map[i]["wants"] + month_map[i]["needs"]) + bills_amount
        if i in month_map else 0.0
        for i in range(1, 13)
    ]
    return _base_graph(months, values, f"Spending Overview {year}")


def build_graph_wants(uid, year):
    conn = db()
    data = conn.execute("""
        SELECT month, COALESCE(SUM(wants), 0) AS wants
        FROM transactions WHERE user_id = ? AND year = ? GROUP BY month
    """, (uid, year)).fetchall()
    conn.close()
    months, values = _monthly_totals(data, "wants")
    return _base_graph(months, values, f"Wants Overview {year}")


def build_graph_needs(uid, year):
    conn = db()
    data = conn.execute("""
        SELECT month, COALESCE(SUM(needs), 0) AS needs
        FROM transactions WHERE user_id = ? AND year = ? GROUP BY month
    """, (uid, year)).fetchall()
    conn.close()
    months, values = _monthly_totals(data, "needs")
    return _base_graph(months, values, f"Needs Overview {year}")


def build_graph_savings(uid, year):
    conn = db()
    data = conn.execute("""
        SELECT month, COALESCE(SUM(savings), 0) AS savings
        FROM transactions WHERE user_id = ? AND year = ? GROUP BY month
    """, (uid, year)).fetchall()
    conn.close()
    months, values = _monthly_totals(data, "savings")
    return _base_graph(months, values, f"Savings Overview {year}")


def month_stats(uid, month, year):
    conn = db()
    stats = conn.execute("""
        SELECT COALESCE(SUM(wants),0)   AS wants,
               COALESCE(SUM(needs),0)   AS needs,
               COALESCE(SUM(savings),0) AS savings
        FROM transactions
        WHERE user_id = ? AND month = ? AND year = ?
    """, (uid, month, year)).fetchone()
    conn.close()
    return stats


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/dashboard")
def dashboard():
    if not logged_in():
        return redirect(url_for("login"))

    gross, username, wallet = user_data()
    month = int(request.args.get("month", datetime.date.today().month))
    year = int(request.args.get("year", datetime.date.today().year))
    monthly = int(net(gross) / 12)

    stats = month_stats(session["user_id"], month, year)

    conn = db()
    goal_row = conn.execute("""
        SELECT needs_goal, wants_goal FROM goals
        WHERE user_id = ? AND month = ? AND year = ?
    """, (session["user_id"], month, year)).fetchone()

    bills = conn.execute(
        "SELECT id, name, day, amount FROM bills WHERE user_id = ? ORDER BY day ASC",
        (session["user_id"],)
    ).fetchall()

    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()["total"]

    saving_goals = conn.execute(
        "SELECT id, name, current_amount, target_amount FROM saving_goals WHERE user_id = ?",
        (session["user_id"],)
    ).fetchall()
    conn.close()

    remaining = monthly - stats["wants"] - (stats["needs"] + bills_amount) - stats["savings"]

    return render_template(
        "dashboard.html",
        username=username,
        net_salary=net(gross),
        monthly=monthly,
        wants=stats["wants"],
        needs=stats["needs"] + bills_amount,
        savings=stats["savings"],
        wallet=wallet,
        remaining=remaining,
        month=month,
        year=year,
        bills=bills,
        bills_amount=bills_amount,
        saving_goals=saving_goals,
        month_name=calendar.month_name[month],
        graph=build_graph(session["user_id"], year),
        current_month=datetime.date.today().month,
        current_year=datetime.date.today().year,
        goals={
            "needs": goal_row["needs_goal"] if goal_row else None,
            "wants": goal_row["wants_goal"] if goal_row else None,
        }
    )


@app.route("/manage", methods=["GET", "POST"])
def manage():
    if not logged_in():
        return redirect(url_for("login"))

    gross, username, wallet = user_data()

    month = int(request.args.get("month", datetime.date.today().month))
    year = int(request.args.get("year", datetime.date.today().year))

    monthly_net = int(net(gross) / 12)

    conn = db()

    bills = conn.execute(
        "SELECT id, name, day, amount FROM bills WHERE user_id = ? ORDER BY day ASC",
        (session["user_id"],)
    ).fetchall()

    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()["total"]

    saving_goals = conn.execute(
        "SELECT id, name, current_amount, target_amount FROM saving_goals WHERE user_id = ?",
        (session["user_id"],)
    ).fetchall()

    if request.method == "POST":
        form_type = request.form.get("form_type")
        wants_val = int(request.form.get("wants") or 0)
        needs_val = int(request.form.get("needs") or 0)
        savings_val = int(request.form.get("savings_actual") or 0)
        stats = month_stats(session["user_id"], month, year)
        existing_spent = (
            stats["wants"] +
            stats["needs"] +
            stats["savings"] +
            bills_amount
        )

        new_total_request = wants_val + needs_val + savings_val
        available_balance = monthly_net - existing_spent

        if new_total_request > available_balance:
            flash(
                "You do not have enough remaining balance for this month!",
                form_type
            )
            conn.close()
            return redirect(url_for("manage", month=month, year=year))

        if new_total_request > 0:
            existing = conn.execute("""
                SELECT id FROM transactions
                WHERE user_id = ? AND month = ? AND year = ?
            """, (
                session["user_id"],
                month,
                year
            )).fetchone()
            if existing:
                conn.execute("""
                    UPDATE transactions
                    SET wants   = wants + ?,
                        needs   = needs + ?,
                        savings = savings + ?
                    WHERE user_id = ? AND month = ? AND year = ?
                """, (
                    wants_val,
                    needs_val,
                    savings_val,
                    session["user_id"],
                    month,
                    year
                ))
            else:
                conn.execute("""
                    INSERT INTO transactions
                    (user_id, month, year, wants, needs, savings)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    session["user_id"],
                    month,
                    year,
                    wants_val,
                    needs_val,
                    savings_val
                ))

            if savings_val:
                conn.execute(
                    "UPDATE users SET savings_wallet = savings_wallet + ? WHERE id = ?",
                    (savings_val, session["user_id"])
                )
                wallet += savings_val

        bill_name = request.form.get("billsname")
        bill_day = request.form.get("billsday")
        bill_amount = request.form.get("billsamount")

        if bill_name and bill_amount and bill_day:

            conn.execute(
                "INSERT INTO bills (user_id, name, amount, day) VALUES (?, ?, ?, ?)",
                (
                    session["user_id"],
                    bill_name,
                    float(bill_amount),
                    int(bill_day)
                )
            )

        transfer_amt = request.form.get("savings")
        savings_name = request.form.get("savings_name")

        if savings_name and transfer_amt:
            transfer_val = float(transfer_amt)
            if wallet >= transfer_val:

                conn.execute(
                    "UPDATE users SET savings_wallet = savings_wallet - ? WHERE id = ?",
                    (transfer_val, session["user_id"])
                )
                conn.execute(
                    """
                    UPDATE saving_goals
                    SET current_amount = current_amount + ?
                    WHERE user_id = ? AND name = ?
                    """,
                    (
                        transfer_val,
                        session["user_id"],
                        savings_name
                    )
                )
                wallet -= transfer_val
            else:
                flash("Not enough in savings! Add to savings and try again.", 'blah')

        conn.commit()

        conn.close()

        return redirect(url_for("manage", month=month, year=year))

    conn.close()
    transfer_amt = request.form.get("savings")
    return render_template(
        "manage.html",
        username=username,
        net_salary=net(gross),
        monthly=monthly_net,
        month=month,
        year=year,
        month_name=calendar.month_name[month],
        current_month=datetime.date.today().month,
        current_year=datetime.date.today().year,
        saving_goals=saving_goals,
        wallet=wallet,
        bills=bills,
        bills_amount=bills_amount,
        transfer_amt=transfer_amt
    )

@app.route("/delete_bill/<int:bill_id>", methods=["POST"])
def delete_bill(bill_id):
    if not logged_in():
        return redirect(url_for("login"))
    conn = db()
    conn.execute("DELETE FROM bills WHERE id = ? AND user_id = ?", (bill_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("manage"))


@app.route("/goals", methods=["GET", "POST"])
def goals():
    if not logged_in():
        return redirect(url_for("login"))

    gross, username, wallet = user_data()
    month = int(request.args.get("month", datetime.date.today().month))
    year = int(request.args.get("year", datetime.date.today().year))
    monthly = int(net(gross) / 12)

    conn = db()

    if request.method == "POST":

        needs_goal = request.form.get("needs_goal")
        wants_goal = request.form.get("wants_goal")
        savings_goal_name = request.form.get("savings_goal_name")
        savings_goal_amt = request.form.get("savings_goal")

        if savings_goal_amt and float(savings_goal_amt) <= 0:
            flash("Savings goal must be greater than 0.", "savings")
            conn.close()
            return redirect(url_for("goals", month=month, year=year))
        
        if needs_goal and float(needs_goal) < 0:
            flash("Needs goal cannot be negative.", "needs")
            conn.close()
            return redirect(url_for("goals", month=month, year=year))

        if wants_goal and float(wants_goal) < 0:
            flash("Wants goal cannot be negative.", "wants")
            conn.close()
            return redirect(url_for("goals", month=month, year=year))

        existing = conn.execute("""
            SELECT id FROM goals
            WHERE user_id = ? AND month = ? AND year = ?
        """, (session["user_id"], month, year)).fetchone()

        if existing:
            conn.execute("""
                UPDATE goals
                SET needs_goal = COALESCE(?, needs_goal),
                    wants_goal = COALESCE(?, wants_goal)
                WHERE user_id = ? AND month = ? AND year = ?
            """, (int(needs_goal) if needs_goal else None,
                  int(wants_goal) if wants_goal else None,
                  session["user_id"], month, year))
        else:
            conn.execute("""
                INSERT INTO goals (user_id, month, year, needs_goal, wants_goal)
                VALUES (?, ?, ?, ?, ?)
            """, (session["user_id"], month, year,
                  int(needs_goal or 0), int(wants_goal or 0)))

        if savings_goal_name and savings_goal_amt:
            conn.execute("""
                INSERT INTO saving_goals (user_id, name, current_amount, target_amount)
                VALUES (?, ?, 0, ?)
            """, (session["user_id"], savings_goal_name, float(savings_goal_amt)))

        conn.commit()
        conn.close()

        return redirect(url_for("goals", month=month, year=year))

    stats = month_stats(session["user_id"], month, year)

    goal_row = conn.execute("""
        SELECT needs_goal, wants_goal FROM goals
        WHERE user_id = ? AND month = ? AND year = ?
    """, (session["user_id"], month, year)).fetchone()

    saving_goals = conn.execute(
        "SELECT * FROM saving_goals WHERE user_id = ?",
        (session["user_id"],)
    ).fetchall()

    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS total FROM bills WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()["total"]

    conn.close()

    remaining = monthly - stats["wants"] - (stats["needs"] + bills_amount) - stats["savings"]

    return render_template(
        "goals.html",
        username=username,
        net_salary=net(gross),
        monthly=monthly,
        month=month,
        year=year,
        month_name=calendar.month_name[month],
        needs=stats["needs"] + bills_amount,
        wants=stats["wants"],
        savings=stats["savings"],
        wallet=wallet,
        remaining=remaining,
        goals={
            "needs": goal_row["needs_goal"] if goal_row else None,
            "wants": goal_row["wants_goal"] if goal_row else None,
        },
        saving_goals=saving_goals,
        bills_amount=bills_amount,
        current_month=datetime.date.today().month,
        current_year=datetime.date.today().year,
    )


@app.route("/transactions")
def transactions():
    if not logged_in():
        return redirect(url_for("login"))

    gross, username, wallet = user_data()

    conn = db()
    rows = conn.execute("""
        SELECT month, year, wants, needs, savings, amount, date
        FROM transactions
        WHERE user_id = ?
        ORDER BY year DESC, month DESC, date DESC
    """, (session["user_id"],)).fetchall()

    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()["total"]

    conn.close()

    safe_rows = [{
        "month": calendar.month_name[r["month"]],
        "year": r["year"],
        "wants": r["wants"] or 0,
        "needs": (r["needs"] or 0) + bills_amount,
        "savings": r["savings"] or 0,
        "amount": r["amount"] or 0,
        "date": r["date"],
    } for r in rows]

    return render_template(
        "transactionhistory.html",
        rows=safe_rows,
        net_salary=net(gross),
        month_name="All",
        month=datetime.date.today().month,
        year=datetime.date.today().year,
        current_year=datetime.date.today().year,
        current_month=datetime.date.today().month,
        monthly=int(net(gross) / 12),
        username=username,
        wallet=wallet,
        gross=net(gross),
    )


@app.route("/statistics")
def statistics():
    if not logged_in():
        return redirect(url_for("login"))

    gross, username, wallet = user_data()
    month = int(request.args.get("month", datetime.date.today().month))
    year = int(request.args.get("year", datetime.date.today().year))
    monthly = int(net(gross) / 12)

    stats = month_stats(session["user_id"], month, year)

    conn = db()
    goal_row = conn.execute("""
        SELECT needs_goal, wants_goal FROM goals
        WHERE user_id = ? AND month = ? AND year = ?
    """, (session["user_id"], month, year)).fetchone()

    bills = conn.execute(
        "SELECT name, day, amount FROM bills WHERE user_id = ? ORDER BY day ASC",
        (session["user_id"],)
    ).fetchall()

    bills_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM bills WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()["total"]
    conn.close()

    remaining = monthly - stats["wants"] - (stats["needs"] + bills_amount) - stats["savings"]

    return render_template(
        "statistics.html",
        username=username,
        net_salary=net(gross),
        monthly=monthly,
        wants=stats["wants"],
        needs=stats["needs"] + bills_amount,
        savings=stats["savings"],
        wallet=wallet,
        remaining=remaining,
        month=month,
        year=year,
        bills=bills,
        bills_amount=bills_amount,
        month_name=calendar.month_name[month],
        graph=build_graph(session["user_id"], year),
        graph_wants=build_graph_wants(session["user_id"], year),
        graph_needs=build_graph_needs(session["user_id"], year),
        graph_savings=build_graph_savings(session["user_id"], year),
        current_month=datetime.date.today().month,
        current_year=datetime.date.today().year,
        goals={
            "needs": goal_row["needs_goal"] if goal_row else None,
            "wants": goal_row["wants_goal"] if goal_row else None,
        },
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for('dashboard'))

    if request.method == "POST":

        username = request.form["username"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not username:
            flash("Username is required")
            return redirect(url_for("register"))

        if not email:
            flash("Email is required")
            return redirect(url_for("register"))

        if not password:
            flash("Password is required")
            return redirect(url_for("register"))

        if not re.fullmatch(r"[^@]+@[^@]+\.[^@]+", email):
            flash("Invalid email address")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters")
            return redirect(url_for("register"))

        if " " in password:
            flash("Password cannot contain spaces")
            return redirect(url_for("register"))

        if not re.search(r"[A-Z]", password):
            flash("Password must contain an uppercase letter")
            return redirect(url_for("register"))

        if not re.search(r"[a-z]", password):
            flash("Password must contain a lowercase letter")
            return redirect(url_for("register"))

        if not re.search(r"[0-9]", password):
            flash("Password must contain a number")
            return redirect(url_for("register"))

        if not re.fullmatch(r"[A-Za-z0-9!@#$%^&*()_+=]+", password):
            flash("Password contains invalid characters")
            return redirect(url_for("register"))

        conn = db()

        existing = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing:
            conn.close()
            flash("Email is already taken")
            return redirect(url_for("register"))

        conn.execute(
            """
            INSERT INTO users (username, email, password, salary)
            VALUES (?, ?, ?, ?)
            """,
            (username, email, password, 0)
        )

        conn.commit()
        conn.close()

        flash("Account created successfully")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for('dashboard'))

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not email or not password:
            flash("All fields are required")
            return redirect(url_for("login"))

        conn = db()

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if not user or user["password"] != password:
            flash("Incorrect email or password")
            return redirect(url_for("login"))

        session["user_id"] = user["id"]
        return redirect(url_for("dashboard"))

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True)