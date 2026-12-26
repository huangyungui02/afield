import { iosPluginAvailable } from '#lib/native/platform.js';
import { registerPlugin } from '@capacitor/core';

interface NativeMapPlugin {
	openPlace(options: {
		name: string;
		address?: string;
		latitude: number;
		longitude: number;
	}): Promise<void>;
	openItinerary(options: {
		title: string;
		date: string;
		items: {
			title: string;
			time: string;
			description: string;
			place?: { id: string; name: string; latitude: number; longitude: number };
		}[];
	}): Promise<{ useWeb: boolean }>;
}

export const NativeMap = registerPlugin<NativeMapPlugin>('NativeMap');
export const nativeMapAvailable = () => iosPluginAvailable('NativeMap');
