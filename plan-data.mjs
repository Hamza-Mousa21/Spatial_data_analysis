import { readFileSync } from 'node:fs';

export const loadLayer = (name) => JSON.parse(readFileSync(new URL('./data/' + name + '.json', import.meta.url)));
