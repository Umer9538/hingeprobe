// Subject C: state is held in one State object that is never replaced,
// so typed text and scroll position should survive fold, rotate and resize.
import 'package:flutter/material.dart';

import 'form_page.dart';

void main() => runApp(const MaterialApp(home: FormPage()));
