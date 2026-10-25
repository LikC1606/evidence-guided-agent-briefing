import json, sys, numpy as np, pandas as pd
from sklearn.metrics import mean_squared_error, r2_score
sub = pd.read_csv(sys.argv[1])
ans = pd.read_csv(sys.argv[2])
rmse = float(np.sqrt(mean_squared_error(ans['SalePrice'], sub['SalePrice'])))
r2 = float(r2_score(ans['SalePrice'], sub['SalePrice']))
print(json.dumps({"rmse": rmse, "r2": r2}))
