import { registerPlugin, type PluginListenerHandle } from '@capacitor/core';
import { createContext } from 'svelte';

interface ComposerOptions {
	id: string;
	text: string;
	revision: number;
	placeholder: string;
	busy: boolean;
	canStop: boolean;
	frame: { x: number; y: number; width: number; height: number };
}

interface ComposerTextEvent {
	id: string;
	text: string;
	revision: number;
}

interface NativeComposerPlugin {
	update(options: ComposerOptions): Promise<void>;
	hide(options: { id: string }): Promise<void>;
	addListener(
		event: 'textChange' | 'submit',
		listener: (event: ComposerTextEvent) => void
	): Promise<PluginListenerHandle>;
	addListener(
		event: 'stop',
		listener: (event: { id: string }) => void
	): Promise<PluginListenerHandle>;
	addListener(
		event: 'layout',
		listener: (event: { id: string; height: number; keyboardOffset: number }) => void
	): Promise<PluginListenerHandle>;
}

export const NativeComposer = registerPlugin<NativeComposerPlugin>('NativeComposer');
export const [getNativeOverlayOpen, setNativeOverlayOpen] = createContext<() => boolean>();
