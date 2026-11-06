// Test-only profile for the M2 verification (does the HPA keep its recommendation history when
// behavior is patched?): 2R for 4 minutes, then R for 9 minutes. Not used in pilot or
// confirmatory runs.
import { action as runAction, perMinute, connectionOptions } from './common.js';

export const action = runAction;

export const options = {
  ...connectionOptions,
  discardResponseBodies: true,
  scenarios: {
    load: {
      executor: 'ramping-arrival-rate',
      exec: 'action',
      startRate: perMinute(2),
      timeUnit: '1m',
      preAllocatedVUs: 50,
      maxVUs: 400,
      stages: [
        { duration: '4m', target: perMinute(2) },
        { duration: '1s', target: perMinute(1) },
        { duration: '8m59s', target: perMinute(1) },
      ],
    },
  },
};
