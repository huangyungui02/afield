import { Capacitor } from '@capacitor/core';

export function iosPluginAvailable(name: string) {
	return Capacitor.getPlatform() === 'ios' && Capacitor.isPluginAvailable(name);
}
