const { withProjectBuildGradle } = require('expo/config-plugins');

const repository = 'https://devrepo.kakao.com/nexus/content/groups/public/';

module.exports = function withKakaoShare(config) {
  return withProjectBuildGradle(config, result => {
    const gradle = result.modResults;
    if (gradle.language !== 'groovy') throw new Error('Android build.gradle must use Groovy.');
    if (!gradle.contents.includes(repository)) {
      const repositories = /allprojects\s*\{\s*repositories\s*\{/;
      if (!repositories.test(gradle.contents)) throw new Error('Expo allprojects repositories were not found.');
      gradle.contents = gradle.contents.replace(repositories, match => match + `
    maven {
      url '${repository}'
      content { includeGroup 'com.kakao.sdk' }
    }`);
    }
    return result;
  });
};
