"""
Take in a .ply file path, then classify every single splat of it, and rewrite 
the object id back to a differnt .ply file 
"""
import os
import pandas as pd
import numpy as np
import pandas as pd
from plyfile import PlyData, PlyElement
from classifier import predict 

def process(input_file, output_file):
    # Read PLY file using plyfile
    with open(input_file, 'rb') as f:
        ply = PlyData.read(f)

    vertex_element = ply['vertex']
    vertex_data = np.array(vertex_element.data)  # Read vertices
    df = pd.DataFrame(vertex_data)

    obj_dc_columns = [f'obj_dc_{i}' for i in range(16)]

    obj_vectors = df[obj_dc_columns].to_numpy(dtype=np.float32)  # (N,16)
    # scale_0, x, y, z, opacity
    object_ids = predict(obj_vectors)  # Expected shape: (N,)``
    print("First 100 object ids", object_ids[:100])

    df['object_id'] = object_ids.astype('int32')
    original_attrs = list(vertex_element.data.dtype.names)
    print("Original attributes:", original_attrs)
    df_reordered = df[original_attrs + ['object_id']]
    
    vertex_array = df_reordered.to_records(index=False)
    new_vertex = PlyElement.describe(vertex_array, 'vertex')

    # write the new ply to a new file
    new_ply = PlyData([new_vertex], text=ply.text, comments=ply.comments)
    new_ply.write(output_file)

# input_file = "classifier_weights/bicycle/iteration_2000/point_cloud.ply"
# output_file = "classifier_weights/bicycle/iteration_2000/point_cloud_with_obj_ids.ply"
input_file = "figurines_seg_prune/point_cloud/iteration_300/point_cloud.ply"
output_file = "figurines_seg_prune/point_cloud/iteration_300/point_cloud_with_obj_ids.ply"
process(input_file, output_file)
