
import math
import numpy as np
from scipy.stats import hmean
from datetime import datetime
import time

class BandwidthPredictor:

    def __init__(self):
        self.bwGroundTruth = []
        self.bwGroundTruth_t = []
        self.bwPredicted = []
        self.bwPredicted_t = []
        self.bwError = []
        self.unit = 100 # T in ms, originally 50
        self.horizon = 5 # use as history
        self.currentTime = -1 
        self.defaultBw = 10 # ~10mbps per second
        self.bw_trace = []
        self.bw_trace_t = []
        self.ratio=0.5 # ratio to deal with negative interpolation result

    def get_time(self):
        return self.currentTime
    
    def _increment_time(self):
        self.currentTime += 1

    def set_unit(self, unit):
        self.unit = unit 

    def add_bandwidth(self, bw):
        self.bwGroundTruth.append(bw)
        self._increment_time()

    def set_horizon(self, h):
        self.horizon = h

    def getGroundTruth(self):
        return self.bwGroundTruth
    
    def getUnitInMs(self):
        return self.unit
    
    def addGroundTruth(self, gt_bw):
        # TODO: error handling for len(self.bwGroundTruth)>self.horizon
        if len(self.bwGroundTruth)==self.horizon:
            self.bwGroundTruth.pop(0)
        self.bwGroundTruth.append(gt_bw)
        
    def add_bw_trace(self, gt_bw, gt_bw_t):
        # add bandwidth measurement data
        # TODO: error handling for len(self.bwGroundTruth)>self.horizon
        if len(self.bw_trace)==self.horizon:
            self.bw_trace.pop(0)
            self.bw_trace_t.pop(0)
        self.bw_trace.append(gt_bw)
        self.bw_trace_t.append(gt_bw_t)
        # print("add bw_traces: ", gt_bw, gt_bw_t, "current length: ", len(self.bw_trace))
        
    def generate_gt(self):
        # TODO: check possible error handling
        # generate the ground truth for prediction
        self.unit = 100 # in ms 
        self.bwGroundTruth = [0] * self.horizon
        self.bwGroundTruth_t = [0] * self.horizon
        curr_time = time.time() # the timestamp for the bw to be predicted
        print("curr_time: ",curr_time)
        time_win_start = curr_time - self.horizon*self.unit/1000.0
        # remove the prediction result outside the window, used for error tracking
        for i in range(len(self.bwPredicted)):
            if self.bwPredicted_t[0]<time_win_start:
                self.bwPredicted_t.pop(0)
                self.bwPredicted.pop(0)
        for i in range(self.horizon):
            self.bwGroundTruth_t[i] = time_win_start+i*self.unit/1000.0
        start_index = len(self.bw_trace)-1
        for i in range(len(self.bw_trace)-1):
            if self.bw_trace_t[i]<=time_win_start and self.bw_trace_t[i+1]>time_win_start:
                start_index = i
                break
        # print("start_index: ", start_index)
        if start_index!=len(self.bw_trace)-1:
            # print("start_index!=len(self.bw_trace)-1")
            for i in range(start_index, len(self.bw_trace)-1):
                temp_t = np.array([self.bw_trace_t[i], self.bw_trace_t[i+1]])
                temp_bw = np.array([self.bw_trace[i], self.bw_trace[i+1]])
                # polyfit with degree 1 fits y = mx + b: m, b = np.polyfit(x, y, 1)
                m, b = np.polyfit(temp_t, temp_bw, 1)
                for j in range(self.horizon):
                    if self.bwGroundTruth_t[j]>=self.bw_trace_t[i] and self.bwGroundTruth_t[j]<=self.bw_trace_t[i+1]:
                        # print("add bwGroundTruth: ",j)
                        self.bwGroundTruth[j] = m*self.bwGroundTruth_t[j]+b
        # print("start_index==len(self.bw_trace)-1")
        temp_t = np.array([self.bw_trace_t[-2], self.bw_trace_t[-1]])
        temp_bw = np.array([self.bw_trace[-2], self.bw_trace[-1]])
        m, b = np.polyfit(temp_t, temp_bw, 1)
        for j in range(self.horizon):
            if self.bwGroundTruth_t[j]>=self.bw_trace_t[-1]:
                # print("add bwGroundTruth: ",j)
                self.bwGroundTruth[j] = m*self.bwGroundTruth_t[j]+b
                
        # print("gt len0:",len(self.bwGroundTruth))
        # for i in range(len(temp_bw)):
        #     print("temp_bw0 ",i,": ",temp_bw[i])
        #     print("temp_t0 ",i,": ",temp_t[i])
        # for i in range(len(self.bwGroundTruth)):
        #     print("gt0 ",i,": ",self.bwGroundTruth[i])
        #     print("gt_t0 ",i,": ",self.bwGroundTruth_t[i])
        # for i in range(len(self.bw_trace)):
        #     print("gt_trace0 ",i,": ",self.bw_trace[i])
        #     print("gt_trace_t0 ",i,": ",self.bw_trace_t[i])
        for i in range(self.horizon):
            if self.bwGroundTruth[0]<=0:
                self.bwGroundTruth.pop(0)
                self.bwGroundTruth_t.pop(0)
        for i in range(1,len(self.bwGroundTruth)):
            if self.bwGroundTruth[i]<=0:
                self.bwGroundTruth[i] = self.bwGroundTruth[i-1]*self.ratio
    
    # input file default unit is 1000 ms per line, bw in Mbps
    # set unit (T) to discretize the file into Mb/(per unit time)
    def read_bandwidth_file(self, file_path):
        # self.bwGroundTruth.append(0)
        with open(file_path, 'r') as file:
            for line in file:
                try:
                    value = float(line.strip())
                    if (self.unit == 1000):
                        self.bwGroundTruth.append(value)
                    else:
                        count = 1000 / self.unit
                        value /= count
                        while (count > 0):
                            self.bwGroundTruth.append(value)
                            count -= 1
                except ValueError:
                    pass

    def get_latest_predicted_bandwidth(self):
        print("currentTime", self.currentTime)
        return self.get_predicted_bandwidth(self.currentTime * self.unit)

    # called every T = 50 ms, input current timestamp since launch
    def get_predicted_bandwidth(self):
        # if not self.bwGroundTruth or len(self.bw_trace)<=1:
        if len(self.bw_trace)<=0:
            return self.defaultBw
        elif len(self.bw_trace)<=1:
            return self.bw_trace[0]
            
        
        # print("trace len:",len(self.bw_trace))
        self.generate_gt()
        
        if len(self.bwGroundTruth)<=1:
            if len(self.bw_trace)>=1:
                return self.bw_trace[-1]
            else:
                return self.defaultBw
        
        # print("gt len:",len(self.bwGroundTruth))
        # for i in range(len(self.bwGroundTruth)):
        #     print("gt ",i,": ",self.bwGroundTruth[i])
        #     print("gt_t ",i,": ",self.bwGroundTruth_t[i])
        # for i in range(len(self.bw_trace)):
        #     print("gt_trace ",i,": ",self.bw_trace[i])
        #     print("gt_trace_t ",i,": ",self.bw_trace_t[i])
        # find current index in ground truth
        # t_index = math.floor(timestamp / self.unit)
        # calculate the error
        # if self.bwPredicted:
        #     # error = (self.bwPredicted[-1] - self.bwGroundTruth[t_index]) / self.bwGroundTruth[t_index]
        #     error = (self.bwPredicted[-1] - self.bwGroundTruth[-1]) / self.bwGroundTruth[-1]
        #     if len(self.bwError)==self.horizon:
        #         self.bwError.pop(0)
        #     self.bwError.append(abs(error))

        # compute harmonic mean over the horizon or fewer if less than horizon
        # horizon_start_index = 0 if t_index < self.horizon else t_index - self.horizon
        # harmonic_bw = hmean(self.bwGroundTruth[horizon_start_index:t_index])
        harmonic_bw = hmean(self.bwGroundTruth)

        max_error = 0
        # error_start_index = 0 if len(self.bwError) < self.horizon else len(self.bwError) - self.horizon
        # for i in range(error_start_index, len(self.bwError)):
        #     max_error = max(max_error, self.bwError[i])
        
        # if len(self.bwError)!=0:
        #     max_error = max(self.bwError)
            

        # predicted_bw = harmonic_bw / (1 + max_error)
        predicted_bw = harmonic_bw
        if math.isnan(predicted_bw):
            predicted_bw = 0
        if (predicted_bw != 0):
            self.bwPredicted.append(harmonic_bw)
            self.bwPredicted_t.append(time.time())

        # throughput (Mb) for next unit
        return predicted_bw if predicted_bw != 0 else 0


'''
Reference: https://dl.acm.org/doi/pdf/10.1145/2785956.2787486
RobustMPC: We assume that the throughput lower bound is
C_t/(1+err), where C_t is obtained using harmonic mean of past 5 chunks, while prediction error err
is the maximum absolute percentage error of the past 5 chunks.
'''