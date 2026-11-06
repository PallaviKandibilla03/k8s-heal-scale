// Burst profile: R throughout, with three 3-minute bursts at 2R starting at minutes 7, 15
// and 21 of the measured phase (minutes 12, 20 and 26 of the test, after 5 min warm-up).
// Each rate change takes 1 s; cool-down at R (10 min).
import { action as runAction, perMinute, connectionOptions } from './common.js';

export const action = runAction;

export const options = {
  ...connectionOptions,
  discardResponseBodies: true,
  scenarios: {
    load: {
      executor: 'ramping-arrival-rate',
      exec: 'action',
      startRate: perMinute(1),
      timeUnit: '1m',
      preAllocatedVUs: 50,
      maxVUs: 400,
      stages: [
        { duration: '12m', target: perMinute(1) },
        { duration: '1s', target: perMinute(2) },
        { duration: '2m59s', target: perMinute(2) },
        { duration: '1s', target: perMinute(1) },
        { duration: '4m59s', target: perMinute(1) },
        { duration: '1s', target: perMinute(2) },
        { duration: '2m59s', target: perMinute(2) },
        { duration: '1s', target: perMinute(1) },
        { duration: '2m59s', target: perMinute(1) },
        { duration: '1s', target: perMinute(2) },
        { duration: '2m59s', target: perMinute(2) },
        { duration: '1s', target: perMinute(1) },
        { duration: '15m59s', target: perMinute(1) },
      ],
    },
  },
};
