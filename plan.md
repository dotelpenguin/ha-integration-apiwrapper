Specs

This is a new home assistant API wrapper.  This is designed to send simple api commands via configured values, and a send button

This is designed to control my h.264 encoders, but can work with any simple endpoints

example we want to send:  http://10.0.13.213/setpro.cgi?playindex=1  this will set the encoder to index(channel) 1

w


* Configured setup for new intigrations
* Host: ip or url of end point http://(10.0.13.213)
* path: Path example of payload (/setpro.cgi?playindex=1) 

* Once entered it will analize the number of definable variables detacted and their type. In this example we have playindex=1.. so that would be playindex as a number.  
* This will become a configurable setting of that type in the intigration.  the next screen should allow us to change the detected type, and the default value if no other is set.
* a intigration button will be created, and when pressed, send the configured variable payload using the host and path, only subsittuting the current value set for the variables
* store returned value from the API/Curl command as a result sensor in HA.


Example. I set "playindex" to 5 in HA. and press send.  It will send http://10.0.13.213/setpro.cgi?playindex=5 to device

