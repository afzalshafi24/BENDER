SQL Backend: extracts telem data from raw telem data sources and dumps them into a SQLlite database

Step 1:
Make sure the sensor or payload of interest is configured in SQL_config.py

Step 2:
Run telem_sql_store to extract and parse out telem data to SQL databases
Sample call here:

	#Location of where the raw telem data is
    	data_dir = r'C:\Users\J33423\OneDrive - NGC\Documents\T1\sample_datasets\J24171'

	#Payload or Sensor Name input
	sensor_name = 't1' 
	
	#Multidir is set to true if processing data in nested directories
    	multi_dir = True  
	
	#Location of where to store database files
    	db_dir = r'C:\Users\J33423\OneDrive - NGC\Documents\T1\SQL_lite_storage\db_dir'

	
	#Class Initialization with input params
    	S = payload_data_store(data_dir, sensor_name, db_dir, multi_dir, 2)
	
	#Decompress TLM files
    	S.start_TLM('compressed')
	
	#Start Storing uncompressed data into sqlite databases
    	S.start_TLM('store')

SQL Frontend: extracts telem data from stored in SQLlite database for a given vcid, monitor and time frame
	Sample call here:
	
	#INPUTS
	db_dir - location of where all the database files are located
	program_name - really its the name of the payload (t1, sbirs, etc) 
	vcid - virtual channel id
	apid - aka pcid aka packet channel id
	ts - time start in this format (year, month, day, hr , min, sec)
	te - time end in this format (year, month, day, hr , min, sec)
	monitor_name - telm mnemonic to query
	
	#OUTPUTS
	t - time samples based on the user defined time window
	d - monitor data samples based on the user defined time window
	
	#Initial Class 
	sql_query = SQL_Query(db_dir, program_name)
	
	#Query a specific monitor
	t, d = sql_query.query_monitors(vcid, apid, ts, te, monitor_name)

		
