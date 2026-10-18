import torch
import torch.nn as nn
import torch.nn.functional as F


class MLM(nn.Module):
    def __init__(
        self,
        vocab_size: int = 50257,
        hidden_size: int = 512,
        intermediate_size: int = 2048,
        sequence_length: int = 128,
    ):
        super().__init__()

        self.sequence_length = sequence_length
        self.token_embedding = nn.Embedding(vocab_size, hidden_size)
        self.position_embedding = nn.Embedding(sequence_length, hidden_size)

        self.encoder_1 = nn.Linear(hidden_size, intermediate_size)
        self.encoder_2 = nn.Linear(intermediate_size, hidden_size)
        self.encoder_3 = nn.Linear(hidden_size, intermediate_size)
        self.encoder_4 = nn.Linear(intermediate_size, hidden_size)

        self.output_head = nn.Linear(hidden_size, vocab_size)

        self.register_buffer(
            "positions",
            torch.arange(sequence_length, dtype=torch.long),
            persistent=False,
        )

    def forward(self, token_indices: torch.Tensor) -> torch.Tensor:
        positions = self.positions[None, :]
        positions = positions.expand(token_indices.shape[0], self.sequence_length)

        hidden = self.token_embedding(token_indices)
        hidden = hidden + self.position_embedding(positions)

        hidden = self.encoder_1(hidden)
        hidden = F.relu(hidden)
        hidden = self.encoder_2(hidden)
        hidden = F.relu(hidden)

        hidden = self.encoder_3(hidden)
        hidden = F.relu(hidden)
        hidden = self.encoder_4(hidden)
        hidden = F.relu(hidden)

        logits = self.output_head(hidden)
        return logits