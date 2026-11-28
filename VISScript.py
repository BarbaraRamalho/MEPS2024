import pandas as pd

pd.set_option("display.max_columns", None)  # show all 50 columns
pd.set_option("display.width", 200)         # avoid wrapping in the terminal

df = pd.read_csv("data/raw/diabetic_data.csv", na_values="?")


print(df.shape)
print(df.dtypes)
print(df.isna().mean().sort_values(ascending=False).head(10))  # missingness
print(df["readmitted"].value_counts(normalize=True))            # outcome
print(df["patient_nbr"].nunique())                              # unique patients
print(df[["time_in_hospital","num_medications","number_outpatient",
          "number_emergency","number_inpatient"]].describe())