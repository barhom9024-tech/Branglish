#!/usr/bin/env python3
"""Patch AndroidManifest.xml and SpeechRecognition.java (7.0.1) for crash-free mic support."""
import sys


def patch_manifest(path: str) -> None:
    with open(path, "r", encoding="utf-8") as f:
        xml = f.read()

    additions = []
    for perm in (
        "android.permission.INTERNET",
        "android.permission.RECORD_AUDIO",
        "android.permission.MODIFY_AUDIO_SETTINGS",
    ):
        tag = f'<uses-permission android:name="{perm}" />'
        if perm not in xml:
            additions.append(f"    {tag}")

    queries_block = """    <queries>
        <intent>
            <action android:name="android.speech.RecognitionService" />
        </intent>
        <intent>
            <action android:name="android.speech.action.RECOGNIZE_SPEECH" />
        </intent>
        <intent>
            <action android:name="android.intent.action.TTS_SERVICE" />
        </intent>
    </queries>"""
    if "android.speech.action.RECOGNIZE_SPEECH" not in xml:
        additions.append(queries_block)

    if additions:
        block = "\n".join(additions) + "\n\n"
        if "<application" in xml:
            xml = xml.replace("<application", block + "    <application", 1)
        else:
            xml = xml.replace("</manifest>", "\n" + "\n".join(additions) + "\n</manifest>", 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(xml)
        print("Patched AndroidManifest.xml")


def patch_speech_recognition(path: str) -> None:
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()

    patches = [
        (
            """                speechRecognizer = SpeechRecognizer.createSpeechRecognizer(bridge.getActivity());
                SpeechRecognitionListener listener = new SpeechRecognitionListener();
                speechRecognizer.setRecognitionListener(listener);
                Logger.info(getLogTag(), "Instantiated SpeechRecognizer in load()");""",
            """                try {
                    if (isSpeechRecognitionAvailable()) {
                        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(bridge.getActivity());
                        speechRecognizer.setRecognitionListener(new SpeechRecognitionListener());
                        Logger.info(getLogTag(), "Instantiated SpeechRecognizer in load()");
                    }
                } catch (Exception ex) {
                    speechRecognizer = null;
                    Logger.error(getLogTag(), "SpeechRecognizer load failed", ex);
                }""",
        ),
        (
            """    @PluginMethod
    public void stop(final PluginCall call) {
        try {
            stopListening();
        } catch (Exception ex) {
            call.reject(ex.getLocalizedMessage());
        }
    }""",
            """    @PluginMethod
    public void stop(final PluginCall call) {
        try {
            stopListening();
            call.resolve();
        } catch (Exception ex) {
            call.reject(ex.getLocalizedMessage());
        }
    }""",
        ),
        (
            """        if (showPopup) {
            startActivityForResult(call, intent, "listeningResult");
        } else {""",
            """        if (showPopup) {
            try {
                startActivityForResult(call, intent, "listeningResult");
            } catch (Exception ex) {
                call.reject("not available: " + ex.getMessage());
            }
        } else {""",
        ),
        (
            """                        if (speechRecognizer != null) {
                            speechRecognizer.cancel();
                            speechRecognizer.destroy();
                            speechRecognizer = null;
                        }

                        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(bridge.getActivity());""",
            """                        if (speechRecognizer == null) {
                            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(bridge.getActivity());
                        } else {
                            try { speechRecognizer.cancel(); } catch (Exception ignore) {}
                        }""",
        ),
        (
            """                    if (SpeechRecognition.this.listening) {
                        speechRecognizer.stopListening();
                        SpeechRecognition.this.listening(false);
                    }
                } catch (Exception ex) {
                    throw ex;
                } finally {""",
            """                    if (SpeechRecognition.this.listening && speechRecognizer != null) {
                        speechRecognizer.stopListening();
                        SpeechRecognition.this.listening(false);
                    }
                } catch (Exception ex) {
                    Logger.error(getLogTag(), "stopListening failed", ex);
                } finally {""",
        ),
        (
            """        @Override
        public void onError(int error) {
            SpeechRecognition.this.stopListening();
            String errorMssg = getErrorText(error);

            if (this.call != null) {
                call.reject(errorMssg);
            }
        }""",
            """        @Override
        public void onError(int error) {
            SpeechRecognition.this.listening(false);
            if (error == 11) {
                try {
                    if (speechRecognizer != null) {
                        speechRecognizer.destroy();
                    }
                } catch (Exception ignore) {}
                speechRecognizer = null;
            }
            String errorMssg = getErrorText(error);
            PluginCall settled = this.call;
            this.call = null;
            if (settled != null) {
                settled.reject(errorMssg);
            }
        }""",
        ),
        (
            """            try {
                JSArray jsArray = new JSArray(matches);

                if (this.call != null) {
                    if (!this.partialResults) {
                        this.call.resolve(new JSObject().put("status", "success").put("matches", jsArray));
                    } else {
                        JSObject ret = new JSObject();
                        ret.put("matches", jsArray);
                        notifyListeners("partialResults", ret);
                    }
                }
            } catch (Exception ex) {
                this.call.resolve(new JSObject().put("status", "error").put("message", ex.getMessage()));
            }""",
            """            try {
                JSArray jsArray = new JSArray(matches != null ? matches : new ArrayList<>());
                PluginCall settled = this.call;
                if (settled != null) {
                    if (!this.partialResults) {
                        this.call = null;
                        settled.resolve(new JSObject().put("status", "success").put("matches", jsArray));
                    } else {
                        JSObject ret = new JSObject();
                        ret.put("matches", jsArray);
                        notifyListeners("partialResults", ret);
                    }
                }
            } catch (Exception ex) {
                PluginCall settled = this.call;
                this.call = null;
                if (settled != null) {
                    settled.reject(ex.getMessage());
                }
            }""",
        ),
        (
            """            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                message = "No speech input";
                break;
            default:""",
            """            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                message = "No speech input";
                break;
            case 10:
                message = "Too many requests";
                break;
            case 11:
                message = "Server disconnected";
                break;
            case 12:
                message = "Language not supported";
                break;
            case 13:
                message = "Language unavailable";
                break;
            default:""",
        ),
    ]

    for i, (old, new) in enumerate(patches):
        count = src.count(old)
        if count != 1:
            sys.exit(f"ERROR: SpeechRecognition patch #{i} matched {count} times")
        src = src.replace(old, new, 1)

    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"Patched SpeechRecognition.java ({len(patches)}/{len(patches)} fixes applied)")


if __name__ == "__main__":
    patch_manifest("android/app/src/main/AndroidManifest.xml")
    patch_speech_recognition(
        "node_modules/@capacitor-community/speech-recognition/android/src/main/java/com/getcapacitor/community/speechrecognition/SpeechRecognition.java"
    )
