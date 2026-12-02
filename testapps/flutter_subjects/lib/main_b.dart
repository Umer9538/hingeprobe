// Subject B: the default `flutter create` app plus a runtime portrait lock.
// The lock is set in Dart, so it does not appear in AndroidManifest.xml.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'main.dart' as base;

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  runApp(const base.MyApp());
}
