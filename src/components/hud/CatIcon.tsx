'use client';

import { MapPin, Archive, Armchair, ArrowUpDown, Box, ConciergeBell, Coffee, Droplets, LogOut, Monitor, Presentation, Route, Server } from 'lucide-react';
import type { Cat } from '@/lib/venue';

const map = {
  reception: ConciergeBell,
  meeting: Presentation,
  cafe: Coffee,
  lounge: Armchair,
  restroom: Droplets,
  server: Server,
  exit: LogOut,
  lift: ArrowUpDown,
  desk: Monitor,
  storage: Archive,
  aisle: Route,
  object: Box,
  pin: MapPin,
};

export const catLabel: Record<Cat, string> = {
  reception: 'Service',
  meeting: 'Meeting',
  cafe: 'Food',
  lounge: 'Lounge',
  restroom: 'Facility',
  server: 'Restricted',
  exit: 'Access',
  lift: 'Transit',
  desk: 'Workspace',
  storage: 'Storage',
  aisle: 'Path',
  object: 'Object',
  pin: 'Custom',
};

export function CatIcon({ cat, size = 16 }: { cat: Cat; size?: number }) {
  const I = map[cat];
  return <I size={size} strokeWidth={2.2} />;
}
