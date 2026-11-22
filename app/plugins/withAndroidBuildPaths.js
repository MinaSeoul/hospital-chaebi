const { withProjectBuildGradle } = require('expo/config-plugins');

const marker = '// Windows CMake build paths';
const configuration = `
${marker}
if (System.getProperty("os.name").startsWith("Windows")) {
    subprojects { p ->
        ["com.android.application", "com.android.library"].each { pluginId ->
            p.plugins.withId(pluginId) {
                p.extensions.getByName("androidComponents").finalizeDsl { android ->
                    android.externalNativeBuild.cmake.buildStagingDirectory = new File(System.getProperty("user.home"), ".cache/hospital-chaebi/" + Integer.toHexString(rootProject.projectDir.absolutePath.hashCode()) + "/" + Integer.toHexString(p.name.hashCode()))
                    android.defaultConfig.externalNativeBuild.cmake.arguments.add("-DCMAKE_OBJECT_PATH_MAX=250")
                }
            }
        }
    }
}
`;

module.exports = function withAndroidBuildPaths(config) {
  return withProjectBuildGradle(config, result => {
    if (result.modResults.language !== 'groovy') throw new Error('Android build.gradle must use Groovy.');
    if (!result.modResults.contents.includes(marker)) {
      const anchor = 'apply plugin: "expo-root-project"';
      if (!result.modResults.contents.includes(anchor)) throw new Error('Expo root plugin declaration was not found.');
      result.modResults.contents = result.modResults.contents.replace(anchor, configuration + '\n' + anchor);
    }
    return result;
  });
};
