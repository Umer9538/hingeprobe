// Subject D: a deliberate bug. The page is keyed on the window size, so every
// size change throws the State away and the typed text and scroll position
// are lost. This is the "layout branch swaps the subtree" failure.
import 'package:flutter/material.dart';

import 'form_page.dart';

void main() => runApp(const MaterialApp(home: _Keyed()));

class _Keyed extends StatelessWidget {
  const _Keyed();

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    return KeyedSubtree(key: ValueKey(size), child: const FormPage());
  }
}
