bicycle_reso_3 contains the file chunks for the bicycle.json file in scenes/bicycle.json.
bicycle_with_object_ids_reso_3 contains the file chunks for the bicycle_with_object_ids.json file in scenes/bicycle.json.
Both of these files have a resolution of 3 in all 5 dimensions (x, y, z, pitch, yaw, roll), however, only the x, y, z, pitch, and yaw are used to distinguish between two viewports. Each file contains 6 lines, the first 2 lines contains the sorted utility values and splat ids corresponding to the first roll angle, the next 2 lines corresponds to the second roll angle, and the last 2 lines correspond to the last roll angle. Essentially the number of lines in the file is ROLL_RESO * 2.  

To increase the number of resolutions, simply alter the number *_RESO number in generate_viewport_utility_files.py.

To generate file chunks using a different .ply scene, you need to supply the corresponding json file in generate_viewport_utility_files.py.
