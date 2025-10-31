import typing
import numpy as np
import time
import math
import json

#SplatSelector takes a list of objects and layers and their utility and size as input, and the available capacity.
#It outputs the selected layers that maximize utility within the time slot.
#Suppose we have N objects and M layers.
#Example execution code is at the bottom of this script.

#inputs:
#  utility: NxM size matrix, with integer utility values.
#  size: NxM matrix, with the size of each layer and object
#  budget: the available capacity

#outputs:
#  selected_layers: NxM size matrix, with "1" meaning the layer should be downloaded, and "0" otherwise.

class SplatSelector:

    def __init__(self,utility,size,budget):
        num_objects = len(utility)
        num_layers = len(utility[0])

        #do a bit of data manipulation for the multiple choice knapsack code, which has a different data input format
        self.items = list(range(num_objects*num_layers))
        self.values = self.__flatten_concatenation(utility)       
        #self.weights = self.__flatten_concatenation([list(range(i,i+num_layers*i,i)) for i in size] #this is for the old version where size was a Mx1 vector
        self.weights = self.__flatten_concatenation(size)
        self.groups = self.__flatten_concatenation([[i]*num_layers for i in range(num_objects)]) # groups: maps each item to its group.
        self.budget = budget
        self.target_budget = 6000 # target budget for normalization

    # private helper function to flatten a list of lists into a single list
    def __flatten_concatenation(self,matrix):
        flat_list = []
        for row in matrix:
            flat_list += row
        return flat_list
    
    # private helper function to normalize the input based on the target budget to improve the execution efficiency
    def __input_normalization(self):
        if self.budget<=self.target_budget:
            return
        scaling_factor = 1.0*self.target_budget/self.budget
        start = time.time()
        # for i in range(len(self.values)):
        #     self.values[i] = scaling_factor*self.values[i]
        for i in range(len(self.weights)):
            self.weights[i] = scaling_factor*self.weights[i]
        self.budget=self.target_budget
        print("Time elapsed for normalization:", round((time.time() - start)*1000,2), "ms")

    # private function to solve multiple choice knapsack problem
    # source: https://gist.github.com/USM-F/1287f512de4ffb2fb852e98be1ac271d
    def __solve_multiple_choice_knapsack(self,
        items: typing.List[object],
        capacity: int,
        weights: typing.List[int],
        values: typing.List[int],
        groups: typing.List[int],
        noLog: bool = True,
        forceLongRun: bool = False
    )-> typing.Tuple[int, typing.List[object]]:
        """
        Solves knapsack where you need to knapsack a bunch of things, but must pick at most one thing from each group of things
        #Example
        items = ['a', 'b', 'c']
        values = [60, 100, 120]
        weights = [10, 20, 30]
        groups = [0, 1, 1]
        capacity = 50
        maxValue, itemList = solve_multiple_choice_knapsack(items, capacity, weights, values, groups)

        Extensively optimized by Travis Drake / EklipZgit by an order of magnitude, original implementation cloned from: https://gist.github.com/USM-F/1287f512de4ffb2fb852e98be1ac271d

        @param items: list of the items to be maximized in the knapsack. Can be a list of literally anything, just used to return the chosen items back as output.
        @param capacity: the capacity of weights that can be taken.
        @param weights: list of the items weights, in same order as items
        @param values: list of the items values, in same order as items
        @param groups: list of the items group id number, in same order as items. MUST start with 0, and cannot skip group numbers.
        @return: returns a tuple of the maximum value that was found to fit in the knapsack, along with the list of optimal items that reached that max value.
        """

        start = time.time()
        timeStart = time.perf_counter()
        # groups: maps each item to its group.
        # groupStartEnds: helps identify the range of item indices that belong to a given group, allowing efficient lookup of previous groups.
        # Each tuple in groupStartEnds is: (start_index (inclusive), end_index(exclusive)) marking the start and end positions in the item list of each group.
        groupStartEnds: typing.List[typing.Tuple[int, int]] = []
        if groups[0] != 0:
            raise AssertionError('Groups must start with 0 and increment by one for each new group. Items should be ordered by group.')

        # lastGroup = -1 # the group ID from the previous iteration.
        # lastGroupIndex = 0 #  index in the list where the last group started.
        # maxGroupSize = 0 # track the largest group seen so far.
        # curGroupSize = 0 # running count of how many items are in the current group.
        # # TODO: Do we really need such a complex loop? The results produced by running this loop should always be the same and can be moved to __init__
        # # TODO: replace the loop with a simpler one
        # for i, group in enumerate(groups):
        #     if group > lastGroup:
        #         if curGroupSize > maxGroupSize:
        #             maxGroupSize = curGroupSize
        #         if lastGroup > -1:
        #             groupStartEnds.append((lastGroupIndex, i))
        #             curGroupSize = 0
        #         if group > lastGroup + 1:
        #             raise AssertionError('Groups must have no gaps. if you have group 0, and 2, group 1 must be included between them.')
        #         lastGroupIndex = i
        #         lastGroup = group

        #     curGroupSize += 1

        # # Close off the last group (since the loop won’t naturally do this at the end).
        # groupStartEnds.append((lastGroupIndex, len(groups)))
        # if curGroupSize > maxGroupSize:
        #     maxGroupSize = curGroupSize
            
        layer_num = 4
        maxGroupSize = layer_num
        # for i in range(len(groups)/layer_num): # 4 layers for each object
        #     groupStartEnds.append((layer_num*i, layer_num*i+layer_num))
        # groupStartEnds = [(i, i + layer_num) for i in range(0, len(groups), layer_num)]
        groupStartEnds = [(i, i + layer_num) for i in range(0, len(groups), layer_num)]
        
        # print(groups)
        # print(groupStartEnds)

        # # if BYPASS_TIMEOUTS_FOR_DEBUGGING:
        # for value in values:
        #     if not isinstance(value, int):
        #         raise AssertionError('values are all required to be ints or this algo will not function')

        n = len(values) # TODO: always equal to num of objects*num of layers
        """We create a 2D table K[i][w]:
        i ranges from 0 to n (number of items)
        w ranges from 0 to capacity (budget)
        K[i][w] represents the maximum utility achievable using the first i items, with capacity w, 
        while respecting the group constraint (only one item per group)."""
        K = [[0 for x in range(capacity + 1)] for x in range(n + 1)] # This creates an (n+1) × (capacity+1) table.
        # K_actual = [[0 for x in range(capacity + 1)] for x in range(n + 1)] # This creates an (n+1) × (capacity+1) table for actual cost
        K_back_track = [[(0, 0) for x in range(capacity + 1)] for x in range(n + 1)] # This creates an (n+1) × (capacity+1) table for back tracking
        """knapsack max values"""

        # TODO: maxGroupSize is always 4? (it should be equal to the num of layers?)
        # print("maxGroupSize:", maxGroupSize)
        maxGrSq = math.sqrt(maxGroupSize)
        # estTime = n * capacity * math.sqrt(maxGroupSize) * 0.00000022
        estTime = n * capacity * maxGroupSize * 0.00022 # 
        print("estTime: ", estTime)
        """rough approximation of the time it will take on MY machine, I set an arbitrary warning threshold"""
        if maxGroupSize == n:
            # this is a special case that behaves like 0-1 knapsack and doesn't multiply by max group size at all, due to the -1 check in the loop below.
            estTime = n * capacity * 0.00000022

        # if estTime > 0.010 and not forceLongRun:
        #     raise AssertionError(f"The inputs (n {n} * capacity {capacity} * math.sqrt(maxGroupSize {maxGroupSize}) {maxGrSq}) are going to result in a substantial runtime, maybe try a different algorithm")
        # if not noLog:
        #     logging.info(f'estimated knapsack time: {estTime:.3f} (n {n} * capacity {capacity} * math.sqrt(maxGroupSize {maxGroupSize}) {maxGrSq})')

        print("Time elapsed bofore searching:", round((time.time() - start)*1000,2), "ms")
        for curCapacity in range(capacity + 1): # For every capacity
            for i in range(n + 1): # For every item
                if i == 0 or curCapacity == 0:
                    K[i][curCapacity] = 0 # If no items or no capacity -> 0 value.
                    # K_actual[i][curCapacity] = 0
                elif weights[i - 1] <= curCapacity: #If the current item fits into the remaining capacity
                    # We consider including it — but only if no other item from its group has already been selected.
                    # sub_max is the best value obtainable if you pick the best possible result from all earlier groups, and leave room for this one.
                    sub_max = 0
                    prev_group = groups[i - 1] - 1
                    subKRow = int(curCapacity - weights[i - 1]+0.4) # add int() to ensure correctly handling the decimal values, 0.4 for approximation
                    # if subKRow<curCapacity - weights[i - 1] and subKRow+1<=curCapacity and K_actual[j][subKRow+1]
                    max_j = 0
                    if prev_group > -1:
                        prevGroupStart, prevGroupEnd = groupStartEnds[prev_group]
                        for j in range(prevGroupStart + 1, prevGroupEnd + 1): # TODO: do we really need a loop here?
                            if groups[j - 1] == prev_group and K[j][subKRow] > sub_max:
                                max_j = j
                                sub_max = K[j][subKRow]
                    if sub_max + values[i - 1]> K[i - 1][curCapacity]:
                        K_back_track[i][curCapacity] = (max_j, subKRow)
                    else:
                        K_back_track[i][curCapacity] = (i-1, curCapacity)
                    K[i][curCapacity] = max(sub_max + values[i - 1], K[i - 1][curCapacity])
                else:
                    K[i][curCapacity] = K[i - 1][curCapacity]
                    K_back_track[i][curCapacity] = (i-1, curCapacity)

        res = K[n][capacity]
        timeTaken = time.perf_counter() - timeStart
        if not noLog:
            logging.info(f"Value Found {res} in {timeTaken:.3f}")
        print("Time elapsed after searching:", round((time.time() - start)*1000,2), "ms")
        includedItems = []
        includedGroups = []
        curCapacity = capacity
        temp_i = n
        actual_cost = 0
        while curCapacity > 0 and temp_i > 0: 
            # print("curr cap: ", curCapacity, " curr_i: ", temp_i)
            (next_i, next_curCapacity) = K_back_track[temp_i][curCapacity]
            if next_curCapacity < curCapacity:
                # print("curr cap: ", curCapacity, " curr_i: ", temp_i-1, " group: ", groups[temp_i-1])
                # print("curr_i: ", temp_i-1, " group: ", groups[temp_i-1])
                includedItems.append(temp_i-1)
                includedGroups.append(groups[temp_i-1])
                actual_cost+=weights[temp_i-1]
            temp_i = next_i
            curCapacity = next_curCapacity
        # print(K_back_track[72][29])
        # print("curCapacity: ", curCapacity, " temp_i: ", temp_i)
        
        print("Total value:", K[n][capacity], " Actual cost: ", actual_cost)
        
        # original back_tracking code
        # w = capacity
        # lastTakenGroup = -1
        # for i in range(n, 0, -1):
        #     if res <= 0:
        #         break
        #     if i == 0:
        #         raise AssertionError(f"i == 0 in knapsack items determiner?? res {res} i {i} w {w}")
        #     if w < 0:
        #         raise AssertionError(f"w < 0 in knapsack items determiner?? res {res} i {i} w {w}")
        #     # either the result comes from the
        #     # top (K[i-1][w]) or from (val[i-1]
        #     # + K[i-1] [w-wt[i-1]]) as in Knapsack
        #     # table. If it comes from the latter
        #     # one/ it means the item is included.
        #     # THIS IS WHY VALUE MUST BE INTS
        #     if res == K[i - 1][int(w)]:
        #         continue

        #     group = groups[i - 1]
        #     if group == lastTakenGroup:
        #         continue

        #     includedGroups.append(group)
        #     lastTakenGroup = group
        #     # This item is included.
        #     if not noLog:
        #         logging.info(
        #             f"item at index {i - 1} with value {values[i - 1]} and weight {weights[i - 1]} was included... adding it to output. (Res {res})")
        #     # print(
        #     #         f"item at index {i - 1} with value {values[i - 1]} and weight {weights[i - 1]} was included... adding it to output. (Res {res})")
        #     includedItems.append(items[i - 1])
        #     print("curr_i: ", i-1, " group: ", groups[i-1])

        #     # Since this weight is included
        #     # its value is deducted
        #     res = res - values[i - 1]
        #     w = w - weights[i - 1]

        uniqueGroupsIncluded = set(includedGroups)
        if len(uniqueGroupsIncluded) != len(includedGroups):
            raise AssertionError("Yo, the multiple choice knapsacker failed to be distinct by groups")

        if not noLog:
            logging.info(
                f"multiple choice knapsack completed on {n} items for capacity {capacity} finding value {K[n][capacity]} in Duration {time.perf_counter() - timeStart:.3f}")

        print("Time elapsed:", round((time.time() - start)*1000,2), "ms")
        
        #JC: convert includedItems to the format that we want
        selected_layers = np.zeros((int(n/maxGroupSize), maxGroupSize), dtype=int)
        for i in includedItems:
            selected_layers[math.floor(i/maxGroupSize),0:i%maxGroupSize+1] = 1
        
        #return K[n][capacity], includedItems
        return selected_layers.tolist()

    #public function to solve multiple choice knapsack
    def solve_multiple_choice_knapsack(self):
        # self.__input_normalization()
        return self.__solve_multiple_choice_knapsack(self.items, self.budget, self.weights, self.values, self.groups)
    
    def __json_files_equal(self, file1, file2):
        try:
            with open(file1, 'r') as f1, open(file2, 'r') as f2:
                data1 = json.load(f1)
                data2 = json.load(f2)
            return data1 == data2
        except Exception as e:
            print(f"Error comparing files: {e}")
            return False
        
    def correctness_check(self):
        # used to check whether the non-normalized version has the same output as the normalized version
        sample_out = 'sample_result_256.json'
        current_out = 'test_result_256.json'
        return self.__json_files_equal(sample_out, current_out)

if __name__ == "__main__":

    #example code to test is below
    correctness_check_flag = False

    #generate random increasing utility functions
    util = np.random.rand(256,4)
    # util = np.random.rand(5,4)
    # 5 objects - 500 splats 
    util[:,1] = util[:,1] + util[:,0]
    util[:,2] = util[:,2] + util[:,1]
    util[:,3] = util[:,3] + util[:,2] 
    util = [[round(i*100)+1 for i in nested] for nested in util] #round up utility to integers for knapsack problem
    
    # load sample data for testing
    if correctness_check_flag:
        with open('sample_util_256.json', 'r') as f:
            util = json.load(f)
    
        # with open('sample_util_256_6000.json', 'w') as f:
            # json.dump(util, f)
    
    # [[55,  139, 180, 194],
    #  [71, 134, 234, 267],
    #  [31, 85, 120, 206],
    #  [15, 75, 160, 170],
    #  [100, 102, 124, 134]]
    # print("utility of objects:", util)

    #generate random sizes
    #size = [1, 2, 3, 4, 5]
    size = np.random.rand(256,4) 
    # size = np.random.rand(5,4)

    size[:,1] = size[:,1] + size[:,0]
    size[:,2] = size[:,2] + size[:,1]
    size[:,3] = size[:,3] + size[:,2] 
    size = [[round(i*10+1) for i in nested] for nested in size]
    
    # load sample data for testing
    if correctness_check_flag:
        with open('sample_size_256.json', 'r') as f:
            size = json.load(f)
        
        # with open('sample_size_256_6000.json', 'w') as f:
        #     json.dump(size, f)
    # print("Asdasd", size)
    # [[4, 12, 14, 11], 
    #  [11, 8, 10, 10], 
    #  [7, 11, 8, 11], 
    #  [5, 10, 8, 2], 
    #  [11, 8, 3, 9]]
    
    # print("Size of each object each layer:", size)

    # predicted bandwidth
    # budget = 100 * 1024  // 104
    # budget = 10
    budget = 500
    # budget = 6000
    print("Budget:", budget)

    #solve the knapsack
    """
    budget = 10
    M = 5 (number of objects)
    N = 4 (layers)

    Utility: [[44, 97, 128, 204],
              [75, 144, 191, 224],
              [22, 117, 146, 227],
              [22, 50, 62, 129],
              [76, 124, 191, 284]]

    Size:   [[4, 5, 13, 18], 
             [7, 10, 18, 20], 
             [9, 19, 24, 24], 
             [6, 14, 21, 27], 
             [1, 11, 20, 28]]

    Output:  [[1, 0, 0, 0], 
              [0, 0, 0, 0], 
              [0, 0, 0, 0], 
              [0, 0, 0, 0], 
              [1, 0, 0, 0]]
    """
    # util = [[44, 97, 128, 204],
    #         [75, 144, 191, 224],
    #         [22, 117, 146, 227],
    #         [22, 50, 62, 129],
    #         [76, 124, 191, 284]]
    
    # size = [[4, 5, 13, 18], 
    #         [7, 10, 18, 20], 
    #         [9, 19, 24, 24], 
    #         [6, 14, 21, 27], 
    #         [2, 11, 20, 28]]
    
    # print("Size", size)
    # print("Utility", util)
    ss = SplatSelector(util,size,budget)
    print()

    result = ss.solve_multiple_choice_knapsack()
    # print(result)
    # print(ss.solve_multiple_choice_knapsack())
    
    # load sample data for testing
    if correctness_check_flag:
        # with open('sample_result.json', 'r') as f:
        #     sample_result = json.load(f)
        
        with open('test_result_256.json', 'w') as f:
            json.dump(result, f)
        print("correctness: ", ss.correctness_check())

# #example code to test is below

# #generate random increasing utility functions
# util = np.random.rand(5,4)
# util[:,1] = util[:,1] + util[:,0]
# util[:,2] = util[:,2] + util[:,1]
# util[:,3] = util[:,3] + util[:,2] 
# util = [[round(i*100)+1 for i in nested] for nested in util] #round up utility to integers for knapsack problem

# print("utility of objects:", util)

# #generate random sizes
# #size = [1, 2, 3, 4, 5]
# size = np.random.rand(5,4)
# size = [[round(i*10+1) for i in nested] for nested in size]
# print("Size of each object each layer:", size)

# # predicted bandwidth
# budget = 10
# print("Budget:", budget)

# #solve the knapsack
# ss = SplatSelector(util,size,budget)
# print()
# print(ss.solve_multiple_choice_knapsack())
