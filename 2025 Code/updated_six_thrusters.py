import json
import serial.tools.list_ports


def myround(x, base=10):
    return base * round(x / base)


import time
import pygame


SEND_EVERY = 0.05
last_send_time = 0
STOP_INT = 1500
STOP = "1500"
button_0 = STOP


pygame.joystick.init()
print(pygame.joystick.get_count())
joystick = [pygame.joystick.Joystick(x) for x in range(pygame.joystick.get_count())]
print(joystick)
pygame.init()


THRESHOLD = 0.8

x_last_speed = 0
y_last_speed = 0
right_x = 0
right_y = 0
s_last_speed = 0
p_last_speed = 0
left_y = 0
left_x = 0
cw_a = True
cw_b = False
cw_c = False
cw_d = True
cw_e = False
cw_f = True
last_sent = {
  "a": 1500,
  "b": 1500,
  "c": 1500,
  "d": 1500,
  "e": 1500,
  "f": 1500,
}


up_thruster_recent_speed = 0 #A+ E up
down_thruster_recent_speed = 0 # b + f down
forward_thruster_recent_speed = 0 # forward  c
backward_thruster_recent_speed = 0  # backwards  d

speed_up_1 = 0
speed_down_1 = 0

speed_fb_min = 1350  # forward & backward minimum
speed_fb_max = 1650  # forward & backward maximum
speed_fb_u_min = 1550  # forward & backward & up minimum
speed_fb_d_max = 1450  # forward & backward & down maximum
speed_ud_max = 1350  # up & down maximum #changed value to 1400
speed_ud_min = 1650  # up & down minimum #changed value to 1600
##################################################################################################################

def max_joy(stick):
    if abs(stick) <= 0.05:
        return False
    count = 0
    for other in (left_x, left_y, right_x, right_y):
        if abs(other) >= abs (stick):
            count += 1
    return count == 1 #only the stick itself is this big


def send_if_changed(thruster, is_cw, strength):
    pulse = myround(translate(strength, -1, 1, 1400, 1600)) #-1 -> 1400, 0 -> 1500
    if not is_cw:
        pulse = translate(pulse, 1400, 1600, 1600, 1400) # CCW prop: mirror around 1500
    pulse= int(pulse)
    if pulse == last_sent[thruster]: #already has it
        return
    last_sent[thruster] = pulse
    writeToSerial(f"{pulse}{thruster}")


def translate(value, leftMin, leftMax, rightMin, rightMax):

    leftSpan = leftMax - leftMin
    valueScaled = float(value - leftMin) / leftSpan
    rightSpan = rightMax - rightMin
    return rightMin + (valueScaled * rightSpan)


def writeToSerial(msg):
    print("writing", msg.encode())
    ser.write(msg.encode())


def readIncomingMessages():
    try:
        return ser.read(500).decode()
    except serial.serialutil.SerialTimeoutException:
        return ""


correctdevice = str()
for port in serial.tools.list_ports.comports():
    if "com6" in port.device.lower():
        correctdevice = port.device
print("Using serial port: ", correctdevice)
ser = serial.Serial(correctdevice, 19200, timeout=1)

ser.reset_input_buffer()
ser.reset_output_buffer()

servoOpen = 180
servoClosed = 0
counter = 0

# log_file = open("events.txt", 'w')
SEND_EVERY =0.05
next_send = 0



while True:
    for event in pygame.event.get(): # 1. read: what happened since last time
        if event.dict.get("axis") == 0:
            left_x = event.dict.get("value")  #flipped so pushing up is positive
        if event.dict.get("axis") == 1:  # thruster's pitching up and down (left joystick, y-axis)
            left_y = event.dict.get("value")
        if event.dict.get("axis") == 2 :  # thruster's going forward to backward (right joystick, x-axis)
            right_x = event.dict.get("value")
        if event.dict.get("axis") == 3:
            right_y = -event.dict.get("value")  #flipped so pushing up is positive

        if event.dict.get("joy") == 0:  # full stop button
            SEND_EVERY = 0.05
            last_send_time = 0
            if event.dict.get("button") == 0:
            #     writeToSerial(str(int(0)) + "y")
                up_thruster_recent_speed = 1500
                down_thruster_recent_speed = 1500
                forward_thruster_recent_speed = 1500
                backward_thruster_recent_speed = 1500
                writeToSerial(str(int(up_thruster_recent_speed)) + "a")
                writeToSerial(str(int(down_thruster_recent_speed)) + "b")
                writeToSerial(str(int(forward_thruster_recent_speed)) + "c")
                writeToSerial(str(int(backward_thruster_recent_speed)) + "d")
                writeToSerial(str(int(forward_thruster_recent_speed)) + "e")
                writeToSerial(str(int(backward_thruster_recent_speed)) + "f")
        ##################################################################################################################
        if event.dict.get("axis") == 4:  # gripper open
            degrees = translate(event.dict.get("value"), -1, 1, 0, 180)
            print(degrees)
            current_time = time.time()
            if current_time > last_send_time + SEND_EVERY:
                last_send_time = current_time
                writeToSerial(str(int(degrees)) + "y")
        if event.dict.get("axis") == 5:  # gripper close
            degrees = translate(event.dict.get("value"), -1, 1, 0, 180)
            print(degrees)
            current_time = time.time()
            if current_time > last_send_time + SEND_EVERY:
                last_send_time = current_time
                writeToSerial(str(int(0)) + "z")

        if time.time() < next_send:               #2. sent less than 0.05 sec ago: go round again
            continue
        next_send = time.time() + SEND_EVERY

        ##################################################################################################################
        ##################################################################################################################
        if max_joy (left_y):  #tilt
            send_if_changed("a", cw_a, -left_y)
            send_if_changed("b", cw_b, -left_y)
            send_if_changed("c", cw_c, 0)
            send_if_changed("d", cw_d, 0)
            send_if_changed("e", cw_e, left_y)
            send_if_changed("f", cw_f, left_y)
        ###########################################################################################################
        elif max_joy (right_y):   #rise/sink
            send_if_changed("a", cw_a, right_y)
            send_if_changed("b", cw_b, right_y)
            send_if_changed("c", cw_c, 0)
            send_if_changed("d", cw_d, 0)
            send_if_changed("e", cw_e, right_y)
            send_if_changed("f", cw_f, right_y)
        ###########################################################################################################
        elif max_joy (left_x):  #turn
            send_if_changed("a", cw_a, 0)
            send_if_changed("b", cw_b, 0)
            send_if_changed("c", cw_c, -left_x)
            send_if_changed("d", cw_d, left_x)
            send_if_changed("e", cw_e, 0)
            send_if_changed("f", cw_f, 0)

        elif max_joy (right_x):  # forward + backwards
            send_if_changed("a", cw_a, 0)
            send_if_changed("b", cw_b, 0)
            send_if_changed("c", cw_c, right_x)
            send_if_changed("d", cw_d, right_x)
            send_if_changed("e", cw_e, 0)
            send_if_changed("f", cw_f, 0)
        #########################################################################################
        else:
            send_if_changed("a", cw_a, 0)
            send_if_changed("b", cw_b, 0)
            send_if_changed("c", cw_c, 0)
            send_if_changed("d", cw_d, 0)
            send_if_changed("e", cw_e, 0)
            send_if_changed("f", cw_f, 0)
            # if up_thruster_recent_speed != STOP_INT:
            #     writeToSerial(STOP + "a")
            #     up_thruster_recent_speed = STOP_INT
            #     writeToSerial(STOP + "e")
            # if down_thruster_recent_speed != STOP_INT:
            #     writeToSerial(STOP + "b")
            #     down_thruster_recent_speed = STOP_INT
            #     writeToSerial(STOP + "f")
            # if forward_thruster_recent_speed != STOP_INT:
            #     writeToSerial(STOP + "c")
            #     forward_thruster_recent_speed = STOP_INT
            # if backward_thruster_recent_speed != STOP_INT:
            #     writeToSerial(STOP + "d")
            #     d_recent_speed = STOP_INT


incoming = readIncomingMessages()

if incoming:
    print(incoming)


# log_file.close()

pygame.time.wait(15)
out = ser.readline()
if out:
    print(out.decode(), end="")
# Write your code here :-)
# Write your code here :-)
# Write your code here :-)
# Write your code here :-)# Write your code here :-)
