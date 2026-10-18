import torch
import torch.nn as nn
import torch.nn.functional as F


class MLM(nn.Module):
    def __init__(
        self,
        vocab_size: int = 50257,
        sequence_length: int = 128,
        d_model: int = 256,
        hidden_dim: int = 1024,
    ):
        super().__init__()

        self.sequence_length = sequence_length

        self.token_embedding = nn.Embedding(vocab_size, d_model)
        self.position_embedding = nn.Embedding(sequence_length, d_model)

        self.input_projection = nn.Linear(d_model, d_model)

        self.first_query = nn.Linear(d_model, d_model)
        self.first_key = nn.Linear(d_model, d_model)
        self.first_value = nn.Linear(d_model, d_model)
        self.first_attention_output = nn.Linear(d_model, d_model)

        self.second_query = nn.Linear(d_model, d_model)
        self.second_key = nn.Linear(d_model, d_model)
        self.second_value = nn.Linear(d_model, d_model)
        self.second_attention_output = nn.Linear(d_model, d_model)

        self.inner = nn.Linear(d_model, hidden_dim)
        self.outer = nn.Linear(hidden_dim, d_model)

        self.decoder = nn.Linear(d_model, vocab_size, bias=False)
        self.decoder.weight = self.token_embedding.weight

        self.register_buffer(
            "positions",
            torch.arange(sequence_length, dtype=torch.long),
            persistent=False,
        )
        self.register_buffer(
            "attention_scale",
            torch.tensor(1.0 / (d_model ** 0.5)),
            persistent=False,
        )

    def _attention(self, hidden, query_layer, key_layer, value_layer, output_layer):
        queries = query_layer(hidden)
        keys = key_layer(hidden)
        values = value_layer(hidden)

        scores = torch.einsum("bqd,bkd->bqk", queries, keys) * self.attention_scale
        weights = F.relu(scores)
        attended = torch.matmul(weights, values)
        return hidden + output_layer(attended)

    def forward(self, token_indices: torch.Tensor) -> torch.Tensor:
        sequence_length = token_indices.shape[1]

        token_embeddings = self.token_embedding(token_indices)
        position_embeddings = self.position_embedding(self.positions[:sequence_length])[None, :, :]
        hidden = token_embeddings + position_embeddings
        hidden = F.relu(self.input_projection(hidden))

        hidden = self._attention(
            hidden,
            self.first_query,
            self.first_key,
            self.first_value,
            self.first_attention_output,
        )
        hidden = self._attention(
            hidden,
            self.second_query,
            self.second_key,
            self.second_value,
            self.second_attention_output,
        )

        hidden = hidden + self.outer(F.relu(self.inner(hidden)))
        return self.decoder(hidden)