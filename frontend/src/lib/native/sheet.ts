import { registerPlugin } from '@capacitor/core';

type Frame = Pick<DOMRect, 'x' | 'y' | 'width' | 'height'>;

export const NativeSheet = registerPlugin<{
	show(options: { id: string; grabber: Frame; close: Frame }): Promise<void>;
	hide(options: { id: string }): Promise<void>;
}>('NativeSheet');
