from flask import Flask, render_template, request, redirect, url_for, jsonify
import json
from main import Catalog, optimize_query, find_best_plan, print_tree

app = Flask(__name__)
app.secret_key = "supersecretkey"
catalog = Catalog()

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/catalog", methods=["GET", "POST"])
def edit_catalog():
    global catalog

    if request.method == "POST":
        catalog_data = json.loads(request.form.get("catalog_data"))

        for table in catalog_data:
            tname = table["name"]
            rows = int(table["rows"])
            catalog.add_table(tname, rows)

            for col in table["columns"]:
                cname = col["name"]
                csize = int(col.get("size", ""))
                distinct = int(col.get("distinct", ""))
                min_val = int(col.get("min", ""))
                max_val = int(col.get("max", ""))
                catalog.add_column(tname, cname, distinct, min_val, max_val,csize)

        if "PI" in table and table["PI"].get("attr"):
            catalog.add_PI_data(tname, table["PI"]["attr"], table["PI"].get("height", 0))


        if "SI" in table and isinstance(table["SI"], dict):
            for attr, si_data in table["SI"].items():
                height = int(si_data.get("height", 0) or 0)
                catalog.add_SI_data(tname, attr, height)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"status": "ok", "catalog": catalog.get_catalog()})
        return redirect(url_for("edit_catalog"))

    try:
        catalog_dict = catalog.get_catalog()
    except Exception as e:
        catalog_dict = {}
        print(f"⚠️ Could not retrieve catalog: {e}")

    frontend_tables = []
    for tname, tdata in catalog_dict.items():
        table_obj = {
            "name": tname,
            "rows": tdata.get("rows", 0),
            "columns": []
        }
        for cname, cdata in tdata.get("columns", {}).items():
            table_obj["columns"].append({
                "name": cname,
                "distinct": cdata.get("distinct", ""),
                "min": cdata.get("min", ""),
                "max": cdata.get("max", ""),
                "size": cdata.get("size", "")
            })
        frontend_tables.append(table_obj)

    return render_template(
        "catalog.html",
        saved_catalog=json.dumps(frontend_tables),
        catalog_dict=catalog_dict
    )

@app.route("/query", methods=["GET", "POST"])
def query_page():
    global catalog
    output = {}
    try:
        catalog_dict = catalog.get_catalog()
    except Exception as e:
        catalog_dict = {}

    if request.method == "POST":
        query_str = request.form.get("query", "").strip()
        if not query_str:
            output["error"] = "Query cannot be empty."
        else:
            try:
                schema = catalog.get_schema()
                plans = optimize_query(query_str, schema)
                best_plan, best_cost = find_best_plan(plans, catalog)
                plan_tree = print_tree(best_plan)
                output.update({
                    "best_plan": str(best_plan),
                    "plan_tree": plan_tree,
                    "cost": best_cost
                })
            except Exception as e:
                output["error"] = f"Error: {str(e)}"

    return render_template("query.html", output=output, catalog_dict=catalog_dict)
if __name__ == "__main__":
    app.run(debug=True)
