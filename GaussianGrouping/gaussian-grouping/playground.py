

import os
import torch
import torch.nn.functional as F

DIM = 16
NUM_CLASSES = 256
classifier = torch.nn.Conv2d(DIM, NUM_CLASSES, kernel_size=1)
state_dict = torch.load('./output/bicycle/point_cloud/iteration_7000/classifier.pth')
classifier.load_state_dict(state_dict)

vec = torch.tensor([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], dtype=torch.float32).reshape(-1, 1, 1)
logits = classifier(vec)
probabilities = F.softmax(logits, dim=0)
predicted_class = torch.argmax(probabilities, dim=0)

print("Predicted_class is:", predicted_class)