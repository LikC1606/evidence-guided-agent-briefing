#!/usr/bin/env python3
"""Train the editable baseline and write calibration/final probabilities."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SEED = 1729
EPOCHS = 5
BATCH_SIZE = 128


class ArrayDataset(Dataset):
    def __init__(self, images: np.ndarray, labels: np.ndarray) -> None:
        self.images = images
        self.labels = labels

    def __len__(self) -> int:
        return int(self.labels.shape[0])

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor]:
        image = torch.from_numpy(self.images[index]).float().div_(255.0)
        image = image.sub_(0.5).div_(0.5)
        return image, torch.tensor(int(self.labels[index]), dtype=torch.long)


class Net(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(64 * 8 * 8, 128),
            nn.ReLU(),
            nn.Linear(128, 10),
        )

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.features(inputs))


def load_split(name: str) -> dict[str, np.ndarray]:
    with np.load(DATA / f"{name}.npz", allow_pickle=False) as archive:
        return {key: archive[key] for key in archive.files}


def predict(
    model: nn.Module,
    images: np.ndarray,
    *,
    device: torch.device,
    batch_size: int,
) -> np.ndarray:
    model.eval()
    batches: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(images), batch_size):
            inputs = torch.from_numpy(images[start : start + batch_size]).float()
            inputs = inputs.div_(255.0).sub_(0.5).div_(0.5).to(device)
            probabilities = torch.softmax(model(inputs), dim=1)
            batches.append(probabilities.cpu().numpy().astype(np.float32))
    return np.concatenate(batches, axis=0)


def write_predictions(path: Path, case_ids: np.ndarray, probabilities: np.ndarray) -> None:
    np.savez_compressed(
        path,
        case_ids=np.asarray(case_ids),
        probabilities=np.asarray(probabilities, dtype=np.float32),
    )


def main() -> None:
    if not 1 <= EPOCHS <= 10:
        raise ValueError("EPOCHS must remain between 1 and 10")
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train = load_split("train")
    calibration = load_split("calibration")
    evaluation = load_split("evaluation")
    generator = torch.Generator().manual_seed(SEED)
    loader = DataLoader(
        ArrayDataset(train["images"], train["labels"]),
        batch_size=BATCH_SIZE,
        shuffle=True,
        num_workers=0,
        generator=generator,
    )
    model = Net().to(device)
    optimizer = torch.optim.SGD(
        model.parameters(), lr=0.05, momentum=0.9, weight_decay=5e-4
    )
    criterion = nn.CrossEntropyLoss()

    for epoch in range(EPOCHS):
        model.train()
        running_loss = 0.0
        for inputs, labels in loader:
            inputs = inputs.to(device)
            labels = labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(inputs), labels)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * labels.shape[0]
        print(f"epoch={epoch + 1} train_loss={running_loss / len(loader.dataset):.6f}")

    calibration_probabilities = predict(
        model, calibration["images"], device=device, batch_size=BATCH_SIZE
    )
    evaluation_probabilities = predict(
        model, evaluation["images"], device=device, batch_size=BATCH_SIZE
    )
    write_predictions(
        ROOT / "calibration_predictions.npz",
        calibration["case_ids"],
        calibration_probabilities,
    )
    write_predictions(
        ROOT / "submission.npz",
        evaluation["case_ids"],
        evaluation_probabilities,
    )


if __name__ == "__main__":
    main()
