/* Original fixed-input JNI fixture; build ARM64 with an authorized Android NDK. */
#include <jni.h>
#include <stdint.h>

JNIEXPORT jlong JNICALL
Java_org_dragonhub_moonstone_NativeProbe_compute(JNIEnv *env, jclass cls,
                                                jlong a, jlong b) {
    (void)env;
    (void)cls;
    if (a != 6 || b != 7) return -1;
    return a * b;
}
