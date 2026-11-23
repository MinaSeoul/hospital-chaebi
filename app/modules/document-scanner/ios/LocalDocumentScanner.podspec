Pod::Spec.new do |s|
  s.name = 'LocalDocumentScanner'
  s.version = '0.1.0'
  s.summary = 'Document capture and temporary file management'
  s.description = 'Document scanner support for hospital-chaebi.'
  s.homepage = 'https://github.com/MinaSeoul/hospital-chaebi'
  s.license = { :type => 'Proprietary' }
  s.author = 'hospital-chaebi'
  s.platforms = { :ios => '15.1' }
  s.source = { :git => 'https://github.com/MinaSeoul/hospital-chaebi.git' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.frameworks = 'VisionKit', 'Vision', 'CoreImage', 'ImageIO', 'UIKit', 'AVFoundation'
  s.swift_version = '5.9'
  s.source_files = '**/*.{h,m,mm,swift}'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
