This folder contains classifier.py, classifySplatsAndConvert.py, and the classfier.pth file and .ply files with obj_dc_0 - obj_dc_15.

iteration_1000 contains the training results for iteration 1000th, iteration_2000 contains the training results for iteration 2000th, and so on. Each iteration_* folder contains:
- classifier.pth, which is the weights for the very simplistic torch.nn.Conv2d(16, 256, kernel_size=1) model. This Conv2d model can classify a splat into one of the 256 classes. It is used in classifier.py to predict the class id of the splat given the 16-dimensional vector ([obj_dc_0, obj_dc_1, ..., obj_dc_15])
- point_cloud.ply is the ply file that contains 16-dimensional Identity Encoding vector obj_dc_0 to obj_dc_15. 
- point_cloud_with_obj_ids.ply is the same as point_cloud.ply except it contains the object_id which correspond to the class of each splat. Object_id ranges from 0 - 255 for this particular model, as we have 256 classes. This file is produced by classifySplatsAndConvert.py, having the object_id in the .ply file is easier when we preprocess the data for segmentation purposes.

You can change the number of classes (e.g., from 256 to 64 using) in the GaussianGrouping repo, which is also uploaded in the Dropbox folder.
