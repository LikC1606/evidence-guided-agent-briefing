import torch
import torch.nn as nn
import torch.nn.functional as F


class MLM:
    def __init__(self, vocab_size=50257, hidden_size=256, sequence_length=128):
        self.token_embedding = nn.Embedding(vocab_size, hidden_size)
        self.position_embedding = nn.Embedding(sequence_length, hidden_size)
        self.hidden_projection = nn.Linear(hidden_size, hidden_size)
        self.output_projection = nn.Linear(hidden_size, vocab_size)
        self.position_ids = torch.arange(sequence_length).unsqueeze(0)

    def forward(self, token_indices):
        token_embeddings = self.token_embedding(token_indices)
        position_embeddings = self.position_embedding(self.position_ids)
        hidden_states = token_embeddings + position_embeddings
        hidden_states = F.relu(self.hidden_projection(hidden_states))
        logits = self.output_projection(hidden_states)
        return logits