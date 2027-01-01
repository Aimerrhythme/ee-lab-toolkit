Synthetic classroom schedule, not a measurement from a real motor or from Gym Electric Motor.

reference_schedule.csv
  time_s              event time (s). The value holds until the next event.
  speed_ref_rad_s     speed reference (rad/s)
  load_torque_nm      load torque (N·m)

  0.00 s  reference 0, no load
  0.05 s  speed reference steps to 100 rad/s
  1.20 s  load torque steps to 0.20 N·m, reference stays 100 rad/s
  2.10 s  speed reference steps down to 60 rad/s, load stays 0.20 N·m

pi_controllers.csv
  Three PI speed-loop gains used as classical baselines:
  slow_pi, baseline_pi, aggressive_pi.
