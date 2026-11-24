Pod::Spec.new do |s|
  s.name = 'LocalDocumentBarcodes'
  s.version = '0.1.0'
  s.summary = 'On-device barcode regions for document redaction'
  s.homepage = 'https://github.com/MinaSeoul/hospital-chaebi'
  s.license = { :type => 'Proprietary' }
  s.author = 'hospital-chaebi'
  s.platforms = { :ios => '15.1' }
  s.source = { :git => 'https://github.com/MinaSeoul/hospital-chaebi.git' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.frameworks = 'Vision', 'ImageIO'
  s.swift_version = '5.9'
  s.source_files = '**/*.{h,m,mm,swift}'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
