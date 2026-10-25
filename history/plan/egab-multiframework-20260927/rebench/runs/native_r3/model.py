import torch


class MLM(torch.nn.Module):
    def __init__(
        self,
        vocab_size: int = 50257,
        sequence_length: int = 128,
        embedding_dim: int = 768,
        hidden_dim: int = 3072,
        mask_token_id: int = 50256,
    ):
        super().__init__()

        self.sequence_length = sequence_length
        self.mask_token_id = mask_token_id

        self.token_embeddings = torch.nn.Embedding(vocab_size, embedding_dim)
        self.position_embeddings = torch.nn.Embedding(sequence_length, embedding_dim)

        self.token_mixer = torch.nn.Linear(embedding_dim, embedding_dim, bias=False)
        self.hidden_projection = torch.nn.Linear(embedding_dim, hidden_dim)
        self.output_projection = torch.nn.Linear(hidden_dim, vocab_size)

        positions = torch.arange(sequence_length, dtype=torch.long)
        self.register_buffer("positions", positions, persistent=False)

    def forward(self, token_indices: torch.Tensor) -> torch.Tensor:
        embeddings = self.token_embeddings(token_indices)
        embeddings = embeddings + self.position_embeddings(self.positions)[None, :, :]

        mixed_embeddings = self.token_mixer(embeddings)
        mixed_embeddings = mixed_embeddings + embeddings
        hidden_states = torch.nn.functional.relu(mixed_embeddings)

        hidden_states = self.hidden_projection(hidden_states)
        hidden_states = torch.nn.functional.relu(hidden_states)
        logits = self.output_projection(hidden_states)

        return logits