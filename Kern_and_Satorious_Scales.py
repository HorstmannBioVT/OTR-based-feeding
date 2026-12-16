import serial
import serial.tools.list_ports
from tkinter import  filedialog, messagebox, simpledialog
from typing import TextIO
from datetime import datetime
import os
import tkinter as tk
import sys
from serial.tools.list_ports_common import ListPortInfo
import time

def askForFile() -> TextIO:
    time = datetime.now().strftime('%Y%m%d_%H%M%S')
    file = filedialog.asksaveasfilename(
        title='Select the output file...',
        filetypes=[("tsv files", '*.tsv')],
        initialfile="OutputWaage"
    )
    fileName = os.path.join(f'{file}_{time}.tsv')
    return open(fileName, "w", encoding='latin-1', buffering=1)

def selectCOMPort():
    ports = serial.tools.list_ports.comports()
    if(len(ports) == 0):
        messagebox.showinfo("Error", "No COM Port detected")
        sys.exit()
    root = tk.Tk()
    root.title("Select COM Port")
    root.geometry("400x500")
    selectedPort = tk.StringVar()
    def setCOMPort(port: ListPortInfo):
        selectedPort.set(port.name)
        root.destroy()
    for port in ports:
        tk.Button(root, text=port, command=lambda port=port: setCOMPort(port)).pack()
    root.mainloop()
    return selectedPort.get()

#Different Outputs of different manufacturers require a query about the balance type
def getBalanceType():
    isSartorius=messagebox.askquestion(title='Balance type',message='Is the selected scale from sartorius?')
    return isSartorius


def main():
    COMPort = selectCOMPort()
    if(COMPort == None):
        messagebox.showinfo("Error", "No COM Port selected")
        sys.exit()
    targetFile = askForFile()
    isSartoriusBalance=getBalanceType()
    # Open serial connection
    ser = serial.Serial(COMPort, 9600, timeout=1) # timeout to enable escaping out of read line
    buffer = ""
    targetFile.write(str(datetime.now())+"\n")
    ser.reset_input_buffer() # drop accumulated buffer
    try:
        while (True):
            line = ser.readline().decode().strip()[:-1] #strip-1 because the g from gramm interfers with excel
            if(line):
                if(isSartoriusBalance == 'yes'): 
                    line=line[:-2]  #with sartorius scale 3 digits have to be deleted
                buffer += line
                targetFile.write(str(datetime.now())+'\t'+line+"\n") #for exact time points in txt file
                targetFile.flush()
                print(line)
            time.sleep(5) #Time interval of value recording in seconds
            ser.reset_input_buffer()
    except OSError as error :
        print(error)
    finally:
        targetFile.flush()
        os.fsync()
        targetFile.close()
    
main()