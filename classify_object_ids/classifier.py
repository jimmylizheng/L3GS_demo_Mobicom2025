"""
A classifier used to predict the object's ID based on the 16-dimension 
Identity Encoding [obj_dc0, obj_dc1, ..., obj_dc15]

To use this, you first need to train the scene and obtain the classifier.pth,
then you can load the classifier.pth onto the Conv2d classifier to classify 
the splats. 

NOTE: If you are training a different scene make sure you change the 
      classifier.pth to that specific scene's! 

NOTE: if you would like less/more classes, you need to retrain the classifier 
      with different number of classes
"""

import os
import torch
import torch.nn.functional as F
import numpy as np

DIM = 16
NUM_CLASSES = 256
classifier = torch.nn.Conv2d(DIM, NUM_CLASSES, kernel_size=1)
# state_dict = torch.load('./classifier_weights/bicycle/iteration_7000/classifier.pth', map_location=torch.device('cpu'))
state_dict = torch.load('figurines_seg_prune/point_cloud/iteration_300/classifier.pth', map_location=torch.device('cpu'))

classifier.load_state_dict(state_dict)

def predict(identity_encoding):
    """
    identity_encoding : a [N, 16] vector where N is the number of splats, and 
                        16 is the Identity Encoding of the 3D Gaussian Splat

    return : The object id of this splat, ranging from 0 - 255
    """
#     assert identity_encoding.shape == (16,), f"Expected shape (16,), but got {identity_encoding.shape}"

#     identity_encoding = identity_encoding.to(torch.float32) # ensure it is float32 
    identity_encoding = torch.from_numpy(identity_encoding)
    identity_encoding = torch.permute(identity_encoding, (1, 0)) # 16 has to be the first dimension
    identity_encoding = identity_encoding.unsqueeze(-1)

    logits = classifier(identity_encoding)
    probabilities = F.softmax(logits, dim=0)
    predicted_class = torch.argmax(probabilities, dim=0)
    return np.array(predicted_class.squeeze(-1))

