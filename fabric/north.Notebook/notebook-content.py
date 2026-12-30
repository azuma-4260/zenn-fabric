# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "32256594-b56f-43f2-ab05-5c200f32cfc4",
# META       "default_lakehouse_name": "minami",
# META       "default_lakehouse_workspace_id": "61b96a79-5765-43b4-8894-ae27ff1bc0c9"
# META     }
# META   }
# META }

# MARKDOWN ********************

# 方角を消した地図で、家の形だけから北を当てる。区画ごとに10、100、300、1,000軒を見たときの正答率を出す。

# PARAMETERS CELL ********************

region = "japan"
bbox = ""
source = "gsi"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

%run minami_lib

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import functions as F

here = f"region = '{region}' AND source = '{source}'"
b = spark.table("building").where(here).where(F.col("area") <= HOUSE).select("version", "cell_y", "cell_x", "heading")
version = b.select("version").first()[0]
k = ["cell_y", "cell_x"]
o = b.groupBy(k).applyInPandas(lambda d: north_guess(d), "cell_y int, cell_x int, houses long, n int, south double, sunny double")
save(o, "north", source, version)
c = spark.table("cell_stats").where(here).where("enough").select(*k, "country", "country_ja", "lat_band")
r = spark.table("north").where(here).join(c, k).toPandas()
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
r.drop(columns=["region", "source", "version"]).to_csv(f"/lakehouse/default/Files/export/{region}_{source}_north.csv", index=False)
print(r.groupby("n").agg(cells=("south", "count"), short=("south", lambda s: s.isna().sum()), median=("south", "median"), over90=("south", lambda s: (s >= .9).sum())))
log_run("north", version, source=source, cells=int(r[k].drop_duplicates().shape[0]))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
