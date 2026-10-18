import torch
import torch.nn as nn
import torch.nn.functional as F


class _Block(nn.Module):
    def __init__(self, d_model: int, num_heads: int, d_ff: int):
        super().__init__()
        self.num_heads = num_heads
        self.head_dim = d_model // num_heads
        self.attention_scale = 1.0 / (self.head_dim ** 0.5)
        self.attention_output_scale = 0.05

        self.q_proj = nn.Linear(d_model, d_model)
        self.k_proj = nn.Linear(d_model, d_model)
        self.v_proj = nn.Linear(d_model, d_model)
        self.o_proj = nn.Linear(d_model, d_model)
        self.fc1 = nn.Linear(d_model, d_ff)
        self.fc2 = nn.Linear(d_ff, d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch_size, sequence_length, _ = x.shape

        q = torch.reshape(self.q_proj(x), (batch_size, sequence_length, self.num_heads, self.head_dim))
        k = torch.reshape(self.k_proj(x), (batch_size, sequence_length, self.num_heads, self.head_dim))
        v = torch.reshape(self.v_proj(x), (batch_size, sequence_length, self.num_heads, self.head_dim))

        scores = torch.einsum("bthd,bshd->bhts", q, k) * self.attention_scale
        weights = torch.relu(scores)
        attended = torch.einsum("bhts,bshd->bthd", weights, v)
        attended = torch.reshape(attended, (batch_size, sequence_length, self.num_heads * self.head_dim))

        x = x + self.o_proj(attended) * self.attention_output_scale
        x = x + self.fc2(torch.relu(self.fc1(x))) * self.attention_output_scale
        return x


class MLM(nn.Module):
    def __init__(
        self,
        vocab_size: int = 50257,
        sequence_length: int = 128,
        d_model: int = 256,
        num_heads: int = 4,
        d_ff: int = 1024,
        num_layers: int = 4,
    ):
        super().__init__()
        self.token_embeddings = nn.Embedding(vocab_size, d_model)
        self.position_embeddings = nn.Embedding(sequence_length, d_model)
        self.register_buffer("positions", torch.arange(sequence_length))

        for layer_index in range(num_layers):
            setattr(self, f"block_{layer_index}", _Block(d_model, num_heads, d_ff))

        self.num_layers = num_layers
        self.output = nn.Linear(d_model, vocab_size)
        self.mask_token_id = 50256

    def forward(self, token_indices: torch.Tensor) -> torch.Tensor:
        x = self.token_embeddings(token_indices) + self.position_embeddings(self.positions[None, :])

        for layer_index in range(self.num_layers):
            block = getattr(self, f"block_{layer_index}")
            x = block(x)

        return self.output(x)