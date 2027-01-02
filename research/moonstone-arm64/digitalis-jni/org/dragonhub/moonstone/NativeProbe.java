package org.dragonhub.moonstone;

/** Original JNI-only fixture, no device privileges or Android dependencies. */
public final class NativeProbe {
    private static native long compute(long a, long b);

    public static void main(String[] args) {
        System.loadLibrary("moonstone_probe");
        long result = compute(6L, 7L);
        if (result != 42L) throw new AssertionError("JNI result mismatch: " + result);
        System.out.println("MOONSTONE_JNI_RESULT=42");
    }
}
