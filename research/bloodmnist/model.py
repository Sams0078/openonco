"""Lightweight PyTorch architectures for 8-class BloodMNIST classification.

Embeds training-split RGB `(mean, std)` normalization and post-hoc temperature `T` as
registered buffers so training, evaluation, and ONNX export share one self-contained graph.
"""

from typing import Literal, cast

import torch
from torch import nn
from torchvision import models

from bloodmnist import NUM_CLASSES

SupportedArch = Literal["resnet18", "mobilenet_v3_small"]
SUPPORTED_ARCHS: tuple[SupportedArch, ...] = ("resnet18", "mobilenet_v3_small")


def _build_backbone(
    arch: SupportedArch,
    num_classes: int,
    img_size: int,
    pretrained: bool,
) -> nn.Module:
    if arch == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT if pretrained else None
        net = models.resnet18(weights=weights)
        if img_size <= 64 and not pretrained:
            # Preserve fine nuclear/cytoplasmic spatial resolution on 28x28 and 64x64 crops.
            net.conv1 = nn.Conv2d(3, 64, kernel_size=3, stride=1, padding=1, bias=False)
            net.maxpool = cast(nn.MaxPool2d, nn.Identity())
        in_features = net.fc.in_features
        net.fc = nn.Linear(in_features, num_classes)
        return cast(nn.Module, net)

    if arch == "mobilenet_v3_small":
        weights_mb = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        mb = models.mobilenet_v3_small(weights=weights_mb)
        last_linear = cast(nn.Linear, mb.classifier[-1])
        mb.classifier[-1] = nn.Linear(last_linear.in_features, num_classes)
        return cast(nn.Module, mb)

    raise ValueError(f"Unsupported architecture '{arch}'. Expected one of {SUPPORTED_ARCHS}.")


class BloodMnistClassifier(nn.Module):
    """8-class peripheral blood cell classifier accepting `[0.0, 1.0]` RGB `(B, 3, H, W)` inputs."""

    channel_mean: torch.Tensor
    channel_std: torch.Tensor
    temperature: torch.Tensor

    def __init__(
        self,
        arch: SupportedArch = "resnet18",
        num_classes: int = NUM_CLASSES,
        img_size: int = 64,
        pretrained: bool = False,
        channel_mean: tuple[float, float, float] = (0.5, 0.5, 0.5),
        channel_std: tuple[float, float, float] = (0.25, 0.25, 0.25),
        temperature: float = 1.0,
    ) -> None:
        super().__init__()
        if temperature <= 0.0:
            raise ValueError("Temperature must be strictly positive.")
        self.arch: SupportedArch = arch
        self.num_classes = num_classes
        self.img_size = img_size

        mean_tensor = torch.tensor(channel_mean, dtype=torch.float32).view(1, 3, 1, 1)
        std_tensor = torch.tensor(channel_std, dtype=torch.float32).view(1, 3, 1, 1)
        temp_tensor = torch.tensor([temperature], dtype=torch.float32)

        self.register_buffer("channel_mean", mean_tensor)
        self.register_buffer("channel_std", std_tensor)
        self.register_buffer("temperature", temp_tensor)

        self.backbone = _build_backbone(arch, num_classes, img_size, pretrained)

    def set_temperature(self, temperature: float) -> None:
        if temperature <= 0.0:
            raise ValueError("Temperature must be strictly positive.")
        self.temperature.fill_(float(temperature))

    def forward_unscaled(self, x: torch.Tensor) -> torch.Tensor:
        normalized = (x - self.channel_mean) / self.channel_std
        logits: torch.Tensor = self.backbone(normalized)
        return logits

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.forward_unscaled(x) / self.temperature
