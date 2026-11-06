// Ramp-up profile: warm-up at 0.5R (5 min); measured phase rises linearly from 0.5R to R
// over 10 min, then holds R (20 min); cool-down at R (10 min).
import { action as runAction, perMinute, connectionOptions } from './common.js';

export const action = runAction;

export const options = {
  ...connectionOptions,
  discardResponseBodies: true,
  scenarios: {
    load: {
      executor: 'ramping-arrival-rate',
      exec: 'action',
      startRate: perMinute(0.5),
      timeUnit: '1m',
      preAllocatedVUs: 50,
      maxVUs: 400,
      stages: [
        { duration: '5m', target: perMinute(0.5) },
        { duration: '10m', target: perMinute(1) },
        { duration: '30m', target: perMinute(1) },
      ],
    },
  },
};
