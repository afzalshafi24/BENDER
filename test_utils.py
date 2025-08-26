import subprocess
import os
import csv

def run_matlab_function(script_path, *args):
    #Runs a specfic function within a MATLAB script using the Windows command line.
    #script_path: The path to the MATLAB script, str
    #args: Arguments to pass to the MATLAB funciton.

    if not os.path.exists(script_path):
        raise FileNotFoundError(f"The script {script_path} doesn't exist")
    
    script_dir = os.path.dirname(script_path)
    script_name = os.path.splitext(os.path.basename(script_path))[0]

    args_str = ', '.join(map(str, args))
    cmd = f'matlab -batch "{script_name}({args_str})'

    try:
        result = subprocess.run(cmd, check=True, shell=True, cwd=script_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.stdout.decode(), result.stderr.decode()
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"An error occured running MATLAB function: {e.stderr.decode()}")

def run_python_script(script_path, *args):
    #Method to launch python scripts 
    args_str = ', '.join(map(str, args))
    
    cmd = f'python {script_path} "{args_str}"'
    subprocess.run(cmd)
    
def open_files(directory, filetype):
    # Opens all files with a specific filetype in a given directory
    # directory: Path to the directory containing the files
    # filetype: File extension (jpg, png, txt, etc)

    for filename in os.listdir(directory):
        if filename.endswith(filetype):
            filepath = os.path.join(directory, filename)
            subprocess.run(filename, cwd=directory, shell=True)
            print(f'Opening {filename}')

def pass_fail_csv_to_dict(path):
    nested_dict = {}

    with open(path, mode='r') as file:
        csv_reader = csv.DictReader(file)

        for row in csv_reader:
            parameter = row.pop('#parameter')
            nested_dict[parameter] = {}

            for key, value in row.items():
                if key.startswith('#'):
                    key = key[1:]
                nested_dict[parameter][key] = parse_string_to_num(value)

    return nested_dict
        
def parse_string_to_num(str):
    for parse in (int, float):
        try:
            return parse(str)
        except ValueError:
            continue
    return str