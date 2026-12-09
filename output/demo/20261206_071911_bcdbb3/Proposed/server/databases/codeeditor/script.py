# Basic PyTorch tensor operation
import torch
import random

x = torch.randn(2, 3, 4)
y = x.transpose(1, 2)
z = y.view(2, 12)
print("z shape:", z.shape)