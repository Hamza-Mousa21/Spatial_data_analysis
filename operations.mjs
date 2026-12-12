// Port of ai_assistant/operations.py for the local plan data.
import { loadLayer } from './plan-data.mjs';
import { getProgress } from './progress.mjs';

const trips = loadLayer('planned_routes').features.map(({ properties }) => properties);
const stops = loadLayer('planned_stops').features.map(({ properties }) => properties);

// Published duration model of build_shift_estimates.py: 3 minutes per km,
// one minute per stop and two minutes per bin.
export function tripEstimates() {
  return trips.map(({ truck, wave, trip, km, stops: stopCount, bins }) => ({
    truck, wave, trip, minutes: Math.ceil(km * 3 + stopCount + 2 * bins),
  }));
}

export function scheduleTrips(fleet, shiftMinutes, reserveMinutes = 0) {
  if (!Number.isInteger(fleet) || fleet < 1 || shiftMinutes <= reserveMinutes || reserveMinutes < 0) {
    throw new Error('أدخل عدد شاحنات موجبًا ووقت احتياط أقل من الوردية.');
  }
  const usableMinutes = shiftMinutes - reserveMinutes;
  const vehicles = Array.from({ length: fleet }, (_, index) => ({ vehicle: index + 1, used: 0, trips: [] }));
  const backlog = [];
  // Longest trips first, then fill the most occupied available shift.
  for (const trip of [...tripEstimates()].sort((a, b) => b.minutes - a.minutes)) {
    const candidates = vehicles.filter((vehicle) => vehicle.used + trip.minutes <= usableMinutes);
    if (!candidates.length) {
      backlog.push(trip);
      continue;
    }
    const vehicle = candidates.reduce((best, item) => (item.used > best.used ? item : best));
    vehicle.trips.push({ ...trip, start: vehicle.used, end: vehicle.used + trip.minutes });
    vehicle.used += trip.minutes;
  }
  return {
    fleet, shiftMinutes, reserveMinutes, usableMinutes,
    assigned: vehicles.reduce((count, vehicle) => count + vehicle.trips.length, 0),
    backlogCount: backlog.length,
    vehicles: vehicles.filter((vehicle) => vehicle.trips.length),
    backlog,
  };
}

export function dailyStatus() {
  const progress = getProgress();
  const rows = [];
  for (const stop of stops) {
    const status = progress[[stop.truck, stop.wave, stop.trip, stop.seq].join('-')];
    if (!status) continue;
    rows.push({ truck: stop.truck, wave: stop.wave, trip: stop.trip, seq: stop.seq, status });
  }
  const done = rows.filter((row) => row.status === 'done').length;
  const blocked = rows.filter((row) => row.status === 'blocked').length;
  return { total: stops.length, done, blocked, remaining: stops.length - done - blocked, rows };
}
