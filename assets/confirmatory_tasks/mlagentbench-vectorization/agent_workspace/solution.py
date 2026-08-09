"""Baseline NumPy Conv2D implementation for the vectorization task."""

from __future__ import annotations

from typing import Union

import numpy as np


def relu(x: np.ndarray) -> np.ndarray:
    return x * (x > 0)


def add_padding(
    x: np.ndarray,
    pad_size: Union[int, list[int], tuple[int, int]],
    pad_value: float = 0,
) -> np.ndarray:
    if x.ndim != 4:
        raise ValueError("input must have shape [batch, height, width, channels]")
    if isinstance(pad_size, int):
        y_pad = x_pad = pad_size
    else:
        y_pad, x_pad = pad_size
    return np.pad(
        x,
        ((0, 0), (y_pad, y_pad), (x_pad, x_pad), (0, 0)),
        mode="constant",
        constant_values=pad_value,
    )


class Conv2DLayer:
    """Small NHWC convolution layer whose forward pass is the edit target."""

    def __init__(
        self,
        input_channels: int,
        num_filters: int,
        kernel_size: int,
        stride: int,
        padding: Union[int, str, None],
        activation: Union[str, None] = "relu",
    ) -> None:
        self.kernel_matrices = np.random.randn(
            kernel_size, kernel_size, input_channels, num_filters
        )
        self.biases = np.random.randn(1, 1, 1, num_filters)
        self.stride = stride
        self.padding = padding
        self.activation = activation

    def convolution_step(
        self,
        image_portion: np.ndarray,
        kernel_matrix: np.ndarray,
        bias: np.ndarray,
    ) -> float:
        if image_portion.shape != kernel_matrix.shape:
            raise ValueError("image portion and kernel must have the same shape")
        return float(np.sum(np.multiply(image_portion, kernel_matrix))) + float(
            bias.reshape(-1)[0]
        )

    def forward(self, features_batch: np.ndarray) -> np.ndarray:
        """Compute the convolution. Replace the nested loops with NumPy vectorization."""

        padding_size = self.padding if isinstance(self.padding, int) else 0
        batch_size, old_height, old_width, _ = features_batch.shape
        filter_size, _, _, filter_count = self.kernel_matrices.shape
        new_height = int(
            (old_height + 2 * padding_size - filter_size) / self.stride
        ) + 1
        new_width = int(
            (old_width + 2 * padding_size - filter_size) / self.stride
        ) + 1
        padded_batch = add_padding(features_batch, padding_size)
        output = np.zeros(
            (batch_size, new_height, new_width, filter_count), dtype=np.float64
        )

        for batch_index in range(batch_size):
            padded_feature = padded_batch[batch_index]
            for height_index in range(new_height):
                for width_index in range(new_width):
                    vertical_start = height_index * self.stride
                    horizontal_start = width_index * self.stride
                    image_portion = padded_feature[
                        vertical_start : vertical_start + filter_size,
                        horizontal_start : horizontal_start + filter_size,
                        :,
                    ]
                    for filter_index in range(filter_count):
                        output[
                            batch_index,
                            height_index,
                            width_index,
                            filter_index,
                        ] = self.convolution_step(
                            image_portion,
                            self.kernel_matrices[:, :, :, filter_index],
                            self.biases[:, :, :, filter_index],
                        )

        return relu(output) if self.activation == "relu" else output
