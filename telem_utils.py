# -*- coding: utf-8 -*-
"""
Created on Wed Jun 26 12:26:46 2024

@author: J33423
"""

import sqlite3
from glob import glob
from os.path import join, split
from datetime import datetime
import re
from numpy import append , empty, ones, array
from sqlalchemy import create_engine, MetaData, select
import json

#A list of common modules for trending or automation tool suite

#Modules mostly used for telem SQL Store Class


def read_cam_file(cam_file_path):
    #Extracts and parses information from CAM file and returns a dict
    #Read CAM file
    
    cam_file_data = {}
    
    with open(cam_file_path, "r") as f:
        cam_file_txt = f.read()
    
    cam_file_data['test_name'] = re.findall('Test Name:\s+(\w+)', cam_file_txt)[0]
    cam_file_data['t'] = re.findall('Test \w+ Time:\s+(\w+)', cam_file_txt)[0]
        
    return cam_file_data

    
    
def make_html_friendly(filepaths):
    #Takes in filepaths or filepath and makes it HTML friendly
    
    #Convert all paths if its a list, otherwise treat as a string
    if type(filepaths) == list:
        html_filepath = [sub.replace('#', '%23').replace(' ', '%20') for sub in filepaths]
    else:
        html_filepath = filepaths.replace('#', '%23').replace(' ', '%20')
        
    return html_filepath

def org_html_files(quicklook_dir, test_type):
    '''
    #Inputs
        quicklook_dir = directory of all the quicklook results are stored
        test_type - 'AFT' or 'TVAC'
    Output - Link to HTML pages stored in a clean dictionary
    '''
    #Get list of all HTML files for a given test type
    all_html_files = make_html_friendly(glob(join(quicklook_dir, '%s*'%test_type)))
    
    #Init AFT dict
    results_dict = {}
    
    #Reorg data
    for html_files in all_html_files:
        
        mdata = re.findall('%s_(\w+)_run(\d+)_(.*?)\.html'%test_type, html_files)
        
        if len(mdata) == 0:
            mdata= re.findall('%s_(\w+)_run(\d+)'%test_type, html_files)
            t_str = ''
        else:
            t_str = mdata[0][2]
            
        test_name = mdata[0][0]
        run_num = mdata[0][1]
        
        #If key does not exist initalize dict
        if test_name not in results_dict.keys():
            results_dict[test_name] = {}
            
        results_dict[test_name][run_num] = {'html_link': split(html_files)[-1],
                                            't_str' : t_str}
        
    
    return results_dict 
            


def get_data_files(data_dir, data_type, multi_dir):
        #Get datafiles from dir
        
        #If multi directories are being processed make sure we turn the recursive 
        #flag on otherwise its not needed
        if multi_dir:
            return glob(join(data_dir, '**', data_type), recursive=True)
        else:
            return glob(join(data_dir, data_type))
        
def hours_passed_since_2024_jan_1(dt):
    #Get reference time to quickly query database files
    
    dt1 = datetime(dt.year, dt.month, dt.day, dt.hour)
    return  (dt1 - datetime(2024,1,1)).total_seconds()/(60*60)

def reorg_pcid_info(pcid_info):
    #Reorg PCID info data for cleaner db storage
    
    mon_list = list(pcid_info.keys())
    db_input = []
    
    for ii in range(0, len(pcid_info[mon_list[0]])):
        db_row = ()
        
        for mon in mon_list:
            db_row = db_row + (pcid_info[mon][ii],)
        
        db_input.append(db_row)
    
    return db_input    
        
def get_sql_col_names(vcid_info_keys):
    #Use vcid_info keys to get the column name
    
    col_names = ''
    
    for key_name in vcid_info_keys[0:-1]:
        col_names = col_names + '%s real,'%(key_name)
        
    col_names = col_names + '%s real'%(vcid_info_keys[-1])
    
    return col_names

def init_sql_tbl(c, tbl_name, col_names):
    #Initialize SQL Lite table
    c.execute("""CREATE TABLE %s (%s)"""%(tbl_name, col_names))

def sql_store(full_db_file, db_input, tbl_name, mon_list):
    #Store parsed out information into .db files
    
    #Connect to database
    conn = sqlite3.connect(full_db_file)
    c = conn.cursor()
    
    #Check if the table exists , if it does not create the table
    c.execute('''SELECT count(name) FROM sqlite_master WHERE type='table' AND name='%s' '''%(tbl_name))
    tbl_exists = c.fetchone()[0] == 1 
    
    if not tbl_exists:
        col_names = get_sql_col_names(mon_list)
        init_sql_tbl(c, tbl_name, col_names)
    

    #Write vcid into to database
    tbl_exp = '?, '*(len(mon_list)-1) + '?'
    sql_cmd = "INSERT INTO %s VALUES (%s);"%(tbl_name, tbl_exp)
    
    c.executemany(sql_cmd, db_input)
    conn.commit()
    
def get_data_from_path(datapath):
    # Will return TVAC metadata given datapath
    
    re_results = re.findall('(\w+)\\\(\w+)\\\Run(\d+)', datapath)
    
    #If re results return empty , that means folder is not in tvac structure, fill
    # in returned variables with dummy data
    if len(re_results) == 0:
        metadata = ('None', 'None', '0')
    else:
        metadata = re_results[0]
        
    return metadata

#Modules mostly used for SQL_Query Class
   
def query_db(db_file, tbl_name, tkey, monitor_keys):
    
    #Open Database connection and get metadata    
    conn, meta_data, engine = open_db_conn(db_file)
    
    #Get data from the Table of interest , obv replace this with user defined
    PCID_tbl = meta_data.tables[tbl_name]
    
    mon_list = (PCID_tbl.columns[tkey],)
    
    #Loop through list of monitors to extract data from
    for monitor_key in monitor_keys:
        #mon_list.append(PCID_tbl.columns[monitor_key])
        print(PCID_tbl.columns.keys())
        mon_list = mon_list + (PCID_tbl.columns[monitor_key],)
    results = extract_raw_db_info(conn, mon_list, engine)    
    
    #Organize query results and send back to class
    return organize_dbdata_to_array(results)

def extract_raw_db_info(conn, mon_list, engine):
    
    #Create Query object based on mon list 
    
    query = select(*mon_list)
    
    # Execute Query
    results = conn.execute(query).fetchall()
    #Close database connection
    engine.dispose()
    
    return results 

    
def open_db_conn(db_file):
    #Connect to databse file and return meta data
    engine = create_engine("sqlite:///" + db_file)
    conn = engine.connect()
    
    #Create MetaData Object
    meta_data = MetaData()
    meta_data.reflect(bind=conn)
    
    return conn, meta_data, engine
    

def organize_dbdata_to_array(results):
    #Organize database values into numpy arrays cleaner filtering
    
    #Get Number of Mons that were extracted by the Query Call
    num_of_mons = len(results[0])
    
    #Initialize array
    rarray = empty((0, num_of_mons))
    
    #Store database query results into array
    
    for r in results:
        
        #C = ones((1,num_of_mons))*r
        C = array([r])
        C = C.reshape(1, num_of_mons)
        
        rarray = append(rarray, C, axis=0)
    
    return rarray
           
def db_file_search(db_list, search_str):
    #Extracts specifc re search params from db files
    
    search_list = []
    
    for db_file in db_list: search_list.append(int(re.findall(search_str, db_file)[0]))
    
    return search_list

#Modules mostly used for Telem Viewer 
    
def plot_external(fig_class, t, d, tconv, test_cfg, test_name, mon_name):
        #Plot Graphs external to GUI
        
        ax = fig_class.add_subplot(111)
        ax.plot(t,d)
        ax.set_title('%s - %s - %s'%(test_cfg, test_name, mon_name))
        ax.set_xlabel('TIME')
        ax.set_ylabel(mon_name)
        fig_class.show()

def make_datestr(t):
    #Converts querytime input to human readable date string 
    datestr = '%04d-%02d-%02d %02d:%02d:%02d'%(t[0], t[1], t[2], t[3], t[4], t[5])
    return datestr

def convert_xtick_lables(xticks, tconv):
    #Converts xtick to human readable labels
    xtick_labels = []
    
    for xtick in xticks:
        xtick_labels.append(tconv(xtick))
        
    return xtick_labels

def read_json(json_file):
    #Read in JSON file and return as a dictionary 
    f = open(json_file)
    
    #Load data from JSON file
    data = json.load(f)
    
    #Close file
    f.close()
    
    return data
    
