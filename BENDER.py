# -*- coding: utf-8 -*-
"""
Created on Mon Jun 17 14:43:23 2024

@author: J33423


Author: Afzal Shafi System Performance
Program : T1/NCTA


Automation Tool suite to pricess data and launch quicklooks based on data availibility 


"""
#Import sys to add modules that are in other directories 
import sys
sys.path.append('../')

from test_utils import run_matlab_function, pass_fail_csv_to_dict, run_python_script
from collections import deque
import numpy as np
from glob import glob
from os.path import join, split, splitext
from telem_sql_store import payload_data_store
from os.path import exists as path_exists
from datetime import datetime 
from threading import Thread
import multiprocessing 
from time import sleep
import configparser
from telem_utils import get_data_from_path, org_html_files, make_html_friendly, read_cam_file
from jinja2 import FileSystemLoader, Environment
from pandas import read_csv
from os import makedirs
from time import time as elapsed_time_cntr
from parse_n_dump_telem import parse_n_dump_telem
import subprocess


class BENDER():
    
    def __init__(self, cfg_file):
    
        #Extract Inputs from Config file
        self.config = configparser.ConfigParser()
        self.config.read(cfg_file)
        
        self.parent_dir = self.config['INPUTS']['parent_dir']
        self.pgem2h5_flg = self.config.getboolean('INPUTS', 'pgem2h5_flg')
        self.pgem2h5_script = self.config['INPUTS']['pgem2h5_script']
        self.sensor_name = self.config['INPUTS']['sensor_name']
        self.db_dir = self.config['INPUTS']['db_dir']
        self.sim_mode = self.config.getboolean('INPUTS', 'sim_mode')
        self.quicklook_results_dir = self.config['INPUTS']['quicklook_results_dir']
        self.xcd2h5_script = self.config['INPUTS']['xcd2h5_script']
        self.datastore_script = self.config['INPUTS']['datastore_script'] 
        
        #Get information for HTML JINJA generation for quicklooks and load template
        full_template_path = split(self.config['INPUTS']['quicklook_html_template'])
        env = Environment(loader=FileSystemLoader(full_template_path[0]))
        self.quicklook_template = env.get_template(full_template_path[1])
        
        full_template_path = split(self.config['INPUTS']['main_page_template'])
        env = Environment(loader=FileSystemLoader(full_template_path[0]))
        self.mainpage_template = env.get_template(full_template_path[1])
        
        #Get name of MAIN PAGE HTML file
        self.mainpage_filename = self.config['INPUTS']['main_page_name']
        
        
        #Init run_dir_queue
        self.run_dir_queue = deque()
        self.curr_run_path = ''
        
        #Set Keep Threading Flag to True
        self.keep_threading = True
        
    def run(self):
        print('\nRunning Automation.....')
        
        
        
        #Start Thread to search for new run dirs that need to be stored
        self.new_rdir_thread = Thread(target=self.find_new_run_dirs)
        
        #Start Thread to start processing data
        self.proc_rdir_thread = Thread(target=self.proc_run_dir_queues)
        
        #Start Thread to start keeping track of thread health
        self.thread_health_thread = Thread(target=self.check_thread_health)
        
        self.new_rdir_thread.start()
        self.proc_rdir_thread.start()
        self.thread_health_thread.start()
        
        self.new_rdir_thread.join()
        self.proc_rdir_thread.join()
        self.thread_health_thread.join()
        
    def check_thread_health(self):
        #Method to monitor thread health, if thread dies kill all threads 
        
        while self.keep_threading:
            if not (self.new_rdir_thread.is_alive() and self.proc_rdir_thread.is_alive()):
                self.keep_threading = False
                print('Run Directory Search Query %d'%int(self.new_rdir_thread.is_alive()))
                print('Run Directory Processing Thread %d'%int(self.proc_rdir_thread.is_alive()))
                print('Closing Program')
                
            sleep(3)
        
        
    def find_new_run_dirs(self):
        #Method to find new run dirs to proccess
        
        while self.keep_threading:
            
            print('Filtering Run dir')
            rdir_not_in_queue = self.run_dir_filter()
            
            #Append to run queue
            if len(rdir_not_in_queue) > 0:
                print('adding %d new run dir to queue....'%len(rdir_not_in_queue))
                print(rdir_not_in_queue)
                
                self.add_2_rundir_queue(rdir_not_in_queue)
            
            print('Num of Run Dirs In Queue: %d\n'%len(self.run_dir_queue))
            sleep(3)
            
    
    def run_dir_filter(self):
        #Looks for run dirs not with end of test file with no auto proc file
        # that is not in the current queue or curr run dir being processed
        
        #Grab the current run dir
        curr_run_dir = self.curr_run_path
        
        #Search for end of test
        end_of_test_rdirs = self.search_4_rdir_wfiles('*End_of_Test.txt')
                
        #Search for storage complete files
        auto_proc_rdirs = self.search_4_rdir_wfiles('*auto_proc_done.txt')
        
        #Do a diff of the two run dirs 
        rdir_diff = np.setdiff1d(end_of_test_rdirs,auto_proc_rdirs)
        
        #Do a diff of the data in the queue to make sure there are no duplicates
        curr_run_dir_queue = list(tuple(self.run_dir_queue) + (curr_run_dir,)
                                  + (self.curr_run_path,))
        return np.setdiff1d(rdir_diff, curr_run_dir_queue)
    
    def proc_run_dir_queues(self):
        #Data will loop through active run dirs ready to be processed
        while self.keep_threading:
            while len(self.run_dir_queue):
                
                #Pop Run Dir Queue
                self.curr_run_path = self.run_dir_queue.popleft()
                
                #Process Current Run dir
                self.proc_run_dir()
                
                #Clear current run variables
                self.curr_run_path = ''
                self.curr_run_path_html = ''
                
            sleep(1)
            
    def proc_run_dir(self):
        #Module to process run dir
        
        self.curr_run_path_html = make_html_friendly(self.curr_run_path)
        
        run_proc_start_t = elapsed_time_cntr()
        
        print('Processing %s'%self.curr_run_path)
        
        #Convert PGEM 2 H5 if h5 coversion is on
        pgem_h5_path = self.pgem2h5()
        
        #Decompress TLM Files
        tlm_img_paths = self.decompress_TLM()
        
        #Once PGEM conversion is complete and TLM storage is complete
        # Lets start data storage
        print('Storing Data in Databases')
        self.database_store(pgem_h5_path, tlm_img_paths)
       
        #Launch Automation Scripts
        print('Processing Quicklook scripts..')
        self.proc_quicklook_scripts()
        
        #Create Storage Complete File
        print('Creating auto_proc_done.txt file in %s'%self.curr_run_path)
        self.create_storage_complete_file()
        sleep(3)
        
        # Print elapsed time after all threads have been executed     
        print('Elapsed Time to process %s : %f seconds'%(self.curr_run_path,elapsed_time_cntr() - run_proc_start_t))
        sleep(3)

        
    def process_external_scripts(self, ext_script, ext_args):
        #Method to process external scripts either in matlab or python
        
        #Check what if its a matlab or python quicklook quicklook script
        script_type = splitext(ext_script)[-1]
        if  script_type == '.m': 
            #Run matlab quicklook script
            print('Executing external MATLAB Script %s with this input %s'%(ext_script, ext_args))
            run_matlab_function(ext_script, f"'{ext_args}'")
        elif script_type == '.py':
            #Run python quicklook script
            print('Executing external Python Script %s with this input %s'%(ext_script, ext_args))
            run_python_script(ext_script, ext_args)
        
    def proc_quicklook_scripts(self):
        #Method to process Quicklook scripts
        run_metadata = get_data_from_path(self.curr_run_path)
        
               
        #Get test_config_key
        test_config_key = self.look_for_quicklook_key(run_metadata[1])
        
        #Check if there is a quicklook script for the given test configuration
        #if so run the quicklook script
        if len(test_config_key) > 0:
            #Get Quicklook script with found key
            quicklook_script = self.config[test_config_key[0]]['quicklook_script']
            
            #Run quicklook script
            try:
                #Run quicklook script
                self.process_external_scripts(quicklook_script, self.curr_run_path)
            except:
                #if it fails write FAIL to the PASS_FAIL.txt
                print('Could not process quicklook script %s in %s'%(quicklook_script, self.curr_run_path))
                self.write_PASS_FAIL_txt('FAIL could not process quicklook')
                
            #Update HTML pages    
            self.create_quicklook_html(run_metadata)
            self.update_mainpage_html()
        
        else:
            print('No quicklook script for %s'%test_config_key)
               
    def look_for_quicklook_key(self, test_name):
        #Method to find quicklook script
        
        #Loop through test config keys to see if there is a match with the
        # extracted test name 
        qidx = np.array([s in test_name for s in self.config.sections()])
        
        #Return test_config key if there is one
        return np.array(self.config.sections())[qidx]
    
    def write_PASS_FAIL_txt(self, msg):
        #Make a PASS_FAIL.txt with a message
        quicklook_dir = join(self.curr_run_path, 'quicklook')
        
        if not path_exists(quicklook_dir):
            makedirs(quicklook_dir)
        pass_fail_txt = join(quicklook_dir, 'PASS_FAIL.txt')
        
        with open(pass_fail_txt, "w") as f:
            f.write(msg) 
            
    def update_mainpage_html(self):
        
        #Method to update the mainpage HTML
        aft_list = org_html_files(self.quicklook_results_dir, 'AFT')
        tvac_list   =  org_html_files(self.quicklook_results_dir, 'TVAC')
        
        rendered_data = self.mainpage_template.render(aft_list = aft_list,
                                                      tvac_list = tvac_list)
        
        self.write_html_file(self.mainpage_filename, rendered_data)
        
    
    def create_quicklook_html(self, run_metadata):
        #Method will be used to read in CSV data and IMG data from quicklook folder to
        # store into HTML page
        
        #Get Metadata
        test_env = run_metadata[0]
        test_name = run_metadata[1]
        run_num = int(run_metadata[2])
        
        #Data check the different type of files in the run dir
        data_check_metadata = self.data_check()
        
        #Get Start and End times from CAM file
        start_cam_file = join(self.curr_run_path, 'Start_of_Test.txt')
        end_cam_file = join(self.curr_run_path, 'End_of_Test.txt')
        
        st = read_cam_file(start_cam_file)['t']
        et = read_cam_file(end_cam_file)['t']
        
        #Read in overall pass fail test status from PASS_FAIL.txt
        #If no txt file exists , set test_result to N/A
        pass_fail_txt_file = glob(join(self.curr_run_path, 'quicklook', '*PASS_FAIL.txt*'))
        if len(pass_fail_txt_file) > 0:
            with open(pass_fail_txt_file[0], 'r') as f:
                test_result = f.read()
        else:
            test_result = 'N/A'
        
        
        #Read table data from CSV file, if it exists
        csv_file = glob(join(self.curr_run_path, 'quicklook', '*.csv'))
        if len(csv_file) > 0:
            pf_results = read_csv(csv_file[0])
        else:
            pf_results = {}
        
        #Extract Header data
        hdr_data = list(pf_results.keys())
        
        #Init Pass Fail List
        pf_list = []
        
        #Put Pass Fail Results in a format to render to template
        if len(pf_results) > 0:
            for row_data in pf_results.itertuples():
                pf_list.append(list(row_data[1:]))
        
        # Get all image files JPG or PNG to put on HTML page
        img_list = make_html_friendly(glob(join(self.curr_run_path, 'quicklook', '*.jpg')))
        img_list = img_list + make_html_friendly(glob(join(self.curr_run_path, 'quicklook', '*.png')))
        
        #Render the quicklook data with respect to the template
        rendered_quicklook_data = self.quicklook_template.render(test_name=test_name, my_list=pf_list, env_name = test_env, 
                                      run_num = run_num, img_list = img_list, 
                                      main_page_link = self.mainpage_filename, 
                                      start_time = st, end_time = et, 
                                      curr_run_dir = make_html_friendly(self.curr_run_path),
                                      hdr_data = hdr_data, 
                                      test_result = test_result.upper(), 
                                      data_check_metadata = data_check_metadata)
        
        #Create filename for new HTML filename
        test_html_file = '%s_%s_run%03d_%s.html'%(test_env, test_name, run_num, et)
        
        self.write_html_file(test_html_file, rendered_quicklook_data)
        
    def data_check(self):
        #Method to Check the number of file types in the run dir
        metadata = {}
        
        #Check number of pgems
        metadata['NUM_PGEMS'] = len(glob(join(self.curr_run_path, '**',
                                              '*.pgem'), recursive=True))
        #Check number of CIMG.TLM files
        metadata['NUM_CIMG'] = len(glob(join(self.curr_run_path, '**',
                                              'CIMG*.TLM'), recursive=True))
        #Check number of IMG.TLM files
        metadata['NUM_IMG'] = len(glob(join(self.curr_run_path, '**',
                                              'IMG*.TLM'), recursive=True))
        #Check number of EXC.TLM files
        metadata['NUM_EXC'] = len(glob(join(self.curr_run_path, '**',
                                              'EXC*.TLM'), recursive=True))
        
        #Check number of PGEM MAT files
        metadata['NUM_PGEM_MAT'] = len(glob(join(self.curr_run_path, '**',
                                              '*pgem_data_cat.mat'), recursive=True))
        
        #Check number of IMG*h5 tlm files
        metadata['NUM_IMG_H5'] = len(glob(join(self.curr_run_path, '**',
                                              'IMG*.h5'), recursive=True))
        #Check number of EXC*h5 tlm files
        metadata['NUM_EXC_H5'] = len(glob(join(self.curr_run_path, '**',
                                              'EXC*.h5'), recursive=True))
        return metadata
    
    
    
    def write_html_file(self, test_html_file, rendered_data):
        #Method to store rendered HTML data from a template into a new HTML file
        with open(join(self.quicklook_results_dir, test_html_file), mode='w', encoding='utf-8') as new_html_file:
            new_html_file.write(rendered_data)
         
    
    def database_store(self, pgem_path, tlm_path):
        #Method to store data into databases
        #call multiprocessing script to store the data in parallel
        cmd = f'python {self.datastore_script} "{pgem_path}" "{tlm_path}" "{self.db_dir}" "{self.xcd2h5_script}"'
        subprocess.run(cmd)
        
        
    def pgem2h5(self):
        #Method to convert PGEM to H5 to prep data for SQL storage
        pgem_folder_path = join(self.curr_run_path, 'PGEM')
        
        if not path_exists(pgem_folder_path):
            return self.curr_run_path
        
        if self.pgem2h5_flg:
            #Process External Script to covert PGEMS to H5
            self.process_external_scripts(self.pgem2h5_script, pgem_folder_path)
        
        return pgem_folder_path     
    
    def decompress_TLM(self):
        #Method to decompress CIMG.TLM and store as H5/IMG.TLM
        tlm_folder_path = join(self.curr_run_path, 'MSN')
        
        #If TLM path exists , decompress TLM data
        if path_exists(tlm_folder_path):
            print('Decompressing CIMGs to IMG and H5 files in this dir %s'%tlm_folder_path)
            tlm_decompress_class = payload_data_store(tlm_folder_path, self.sensor_name, self.db_dir, True, 2)
            tlm_decompress_class.start_TLM('compressed')
            return tlm_folder_path
        else:
            return self.curr_run_path
    
    def search_4_rdir_wfiles(self, search_str):
        #Method to search for specfic files within the run dir
        
        rdir = []
        pdir = glob(join(self.parent_dir, '**', search_str), recursive=True)
        
        for tmp in pdir:
            rdir.append(split(tmp)[0])
            
        return rdir
    
    def add_2_rundir_queue(self, rdirs):
        #Methond to add new run dirs found to run queue
        
        for rdir2add in rdirs:
            self.run_dir_queue.append(rdir2add)
        
    def create_storage_complete_file(self):
        sc_file = join(self.curr_run_path, 'auto_proc_done.txt')
        
        #Write to Storage Complete file
        with open(sc_file, "w") as f:
            
            dt_now = datetime.now()
            f.write("Time Completed: %s"%( dt_now.strftime('%Y_%m_%d_%H_%M_%S')))
        
        
        
        
        
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Unit number not specified\npython BENDER.py <UNIT_NUM>')
    else:

        unit_num = int(sys.argv[1])
        cfg_file = rf'tvac_config\tvac_automation_unit{unit_num}.ini'
        print(cfg_file)
        print(f'Starting BENDER for UNIT {unit_num} using config: {cfg_file}\n')
        auto_class = BENDER(cfg_file)
        auto_class.run()
    
    
    
