# Shared settings for the Speczone 2100 build. Source this; do not run it.
export SZ=${SZ:-$HOME/speczone}
export TC=$SZ/toolchain DL=$SZ/dl
export NDK=$TC/ndk ANDROID_NDK_ROOT=$TC/ndk ANDROID_NDK_HOME=$TC/ndk
export JAVA_HOME=$TC/jdk
export API=28 ABI=arm64-v8a TRIPLE=aarch64-linux-android
export PREFIX=$SZ/prefix          # cross-compiled libraries land here
export DEPSRC=$SZ/deps            # unpacked library sources
export WZSRC=$SZ/warzone2100      # patched 4.7.0 engine source
export WZBUILD=$SZ/build-android
export LLVM=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin
export PATH=$JAVA_HOME/bin:$LLVM:$PATH
# WSL is limited to 3 GB of RAM and 2 CPUs here
export JOBS=${JOBS:-2}
CMAKE_ANDROID=(
  -G Ninja
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
  -DANDROID_ABI=$ABI -DANDROID_PLATFORM=android-$API -DANDROID_STL=c++_shared
  -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_FIND_ROOT_PATH="$PREFIX" -DCMAKE_PREFIX_PATH="$PREFIX"
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_POLICY_VERSION_MINIMUM=3.5
)
