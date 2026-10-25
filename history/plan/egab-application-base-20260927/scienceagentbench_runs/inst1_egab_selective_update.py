import os
import numpy as np
import pandas as pd
import deepchem as dc
from deepchem.feat import CircularFingerprint
from deepchem.models import MultitaskClassifier

# EGAB update: no_change
DATA_DIR = "benchmark/datasets/clintox"
TRAIN_PATH = os.path.join(DATA_DIR, "clintox_train.csv")
TEST_PATH = os.path.join(DATA_DIR, "clintox_test.csv")
OUTPUT_PATH = "pred_results/clintox_test_pred.csv"

TASKS = ["FDA_APPROVED", "CT_TOX"]
N_FEATURES = 1024
SEED = 42

np.random.seed(SEED)

train_df = pd.read_csv(TRAIN_PATH)
test_df = pd.read_csv(TEST_PATH)

featurizer = CircularFingerprint(size=N_FEATURES)

train_features = featurizer.featurize(train_df["smiles"].tolist())
test_features = featurizer.featurize(test_df["smiles"].tolist())

train_labels = train_df[TASKS].to_numpy(dtype=np.float32)
train_labels = np.nan_to_num(train_labels, nan=0.0)

train_dataset = dc.data.NumpyDataset(
    X=train_features,
    y=train_labels,
    w=np.ones(len(train_df), dtype=np.float32),
    ids=train_df["smiles"].to_numpy(),
)

test_dataset = dc.data.NumpyDataset(
    X=test_features,
    w=np.ones(len(test_df), dtype=np.float32),
    ids=test_df["smiles"].to_numpy(),
)

model = MultitaskClassifier(
    n_tasks=len(TASKS),
    n_features=N_FEATURES,
    layer_sizes=[1000],
    dropouts=0.5,
    learning_rate=0.001,
    batch_size=100,
)

model.fit(train_dataset, nb_epoch=50)

probabilities = np.asarray(model.predict(test_dataset))
probabilities = probabilities.reshape(len(test_df), len(TASKS))

pred_df = pd.DataFrame(
    {
        "smiles": test_df["smiles"].to_numpy(),
        "FDA_APPROVED_prob": probabilities[:, 0],
        "CT_TOX_prob": probabilities[:, 1],
    }
)

os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
pred_df.to_csv(OUTPUT_PATH, index=False)